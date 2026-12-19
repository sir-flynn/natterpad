"""The update item in the app's menu: looks for a new version, then installs it, each when it is chosen."""
import logging
import sys
import threading
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Protocol

from ..sessions import Sessions
from ..updates.errors import UpdateError
from ..updates.manifest import Release
from ..updates.monitor import UpdateMonitor
from ..updates.releases import find_newer
from ..version import Version

log = logging.getLogger(__name__)

_POLL = 0.1
_INSTALLER_DONE = 30.0  # it starts this app just before it ends

Between = Callable[[], None]
# Downloads and checks a release. Gives what replaces the app and starts the new one, which doesn't return
# unless it fails.
Prepare = Callable[[Release, Between], AbstractContextManager[Callable[[], None]]]


class Menu(Protocol):
    """Where updates are shown. Nothing here may raise."""

    def show_update(self, version: Version | None, busy: str = "") -> None:
        """Offer this version, or else to check for one. busy replaces the item's text while it can't be chosen."""

    def tell(self, text: str) -> None:
        """A notification."""


class Updates:
    def __init__(self, menu: Menu, prepare: Prepare, clean_up: Callable[[], None]) -> None:
        self._menu = menu
        self._prepare = prepare
        self._clean_up = clean_up
        self._sessions: Sessions | None = None  # until dictation works, which a bad release may prevent
        self._replacing = False
        self._available: Version | None = None
        self._pausing = threading.Lock()  # guards the first two fields
        self._installing = threading.Lock()  # also held while old downloads are deleted

    def start(self) -> None:
        """Called before dictation starts, so that a version where it doesn't work can still be replaced.

        Running from source, there is no app to replace.
        """
        if getattr(sys, "frozen", False):
            UpdateMonitor(self._wait_until_idle, self._found).start()
            threading.Thread(target=self._delete_old, name="clean-up", daemon=True).start()

    def use(self, sessions: Sessions) -> None:
        """Phrases can start from now on, and updates have to wait for them."""
        with self._pausing:
            self._sessions = sessions
            if self._replacing:
                sessions.pause()

    def _wait_until_idle(self) -> None:
        if self._sessions:
            self._sessions.wait_until_idle()

    def _delete_old(self) -> None:
        time.sleep(_INSTALLER_DONE)
        with self._installing:
            self._clean_up()

    def _found(self, version: Version, news: bool) -> None:
        if self._installing.locked():
            return
        self._available = version
        self._menu.show_update(version)
        if news:
            self._tell_available(version)

    def _tell_available(self, version: Version) -> None:
        self._menu.tell(f"Natterpad {version} is available. To install it, click Natterpad's icon and choose Update.")

    def choose(self) -> None:
        """Returns at once. The menu shows how it goes."""
        threading.Thread(target=self._act, name="update", daemon=True).start()

    def _act(self) -> None:
        if not getattr(sys, "frozen", False):
            self._menu.tell("Natterpad is running from its source, so update that folder instead.")
            return
        if not self._installing.acquire(blocking=False):
            return
        offered = self._available
        failed, unchanged = "The update failed.", " You still have the old version."
        if not offered:
            failed, unchanged = "Looking for a new version failed.", ""
        try:
            self._menu.show_update(offered, "Checking for updates…")
            release = find_newer()
            self._available = release.version if release else None
            if release is None:
                self._menu.tell("You already have the newest version.")
                return
            if not offered:
                log.info("%s is available", release.version)
                self._tell_available(release.version)
                return
            log.info("updating to %s", release.version)
            self._menu.show_update(release.version, f"Downloading {release.version}…")
            with self._prepare(release, self._wait_until_idle) as replace:
                self._menu.show_update(release.version, f"Installing {release.version}…")
                self._replace(replace)
        except UpdateError as err:
            log.warning("the update failed: %s", err)
            self._menu.tell(f"{err}{unchanged}")
        except Exception as err:
            log.error("the update failed: %s", type(err).__name__)
            self._menu.tell(f"{failed}{unchanged}")
        finally:
            self._menu.show_update(self._available)
            self._installing.release()

    def _replace(self, replace: Callable[[], None]) -> None:
        while not self._pause():
            time.sleep(_POLL)
        try:
            replace()
        finally:
            with self._pausing:
                self._replacing = False
                if self._sessions:
                    self._sessions.resume()

    def _pause(self) -> bool:
        with self._pausing:
            self._replacing = self._sessions is None or self._sessions.pause()
            return self._replacing
