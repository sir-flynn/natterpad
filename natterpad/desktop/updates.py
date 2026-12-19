"""The Update item in the app's menu: shows what is available, and installs it when it is chosen."""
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
        """Show the items for this version, or none. busy replaces the item's text while it can't be chosen."""

    def tell(self, text: str) -> None:
        """A notification."""


class Updates:
    def __init__(self, menu: Menu, prepare: Prepare, clean_up: Callable[[], None]) -> None:
        self._menu = menu
        self._prepare = prepare
        self._clean_up = clean_up
        self._available: Version | None = None
        self._installing = threading.Lock()  # also held while old downloads are deleted

    def start(self, sessions: Sessions) -> None:
        """Called once, when dictation is ready. Running from source, there is no app to replace."""
        self._sessions = sessions
        if getattr(sys, "frozen", False):
            UpdateMonitor(sessions.wait_until_idle, self._found).start()
            threading.Thread(target=self._delete_old, name="clean-up", daemon=True).start()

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
            self._menu.tell(f"Natterpad {version} is available. "
                            "To install it, click Natterpad's icon and choose Update.")

    def install(self) -> None:
        """Returns at once. The menu shows how it goes."""
        threading.Thread(target=self._install, name="update", daemon=True).start()

    def _install(self) -> None:
        if not self._installing.acquire(blocking=False):
            return
        try:
            release = find_newer()
            self._available = release.version if release else None
            if release is None:
                self._menu.tell("You already have the newest version.")
                return
            log.info("updating to %s", release.version)
            self._menu.show_update(release.version, f"Downloading {release.version}…")
            with self._prepare(release, self._sessions.wait_until_idle) as replace:
                self._menu.show_update(release.version, f"Installing {release.version}…")
                self._replace(replace)
        except UpdateError as err:
            log.warning("the update failed: %s", err)
            self._menu.tell(f"{err} You still have the old version.")
        except Exception as err:
            log.error("the update failed: %s", type(err).__name__)
            self._menu.tell("The update failed. You still have the old version.")
        finally:
            self._menu.show_update(self._available)
            self._installing.release()

    def _replace(self, replace: Callable[[], None]) -> None:
        while not self._sessions.pause():
            time.sleep(_POLL)
        try:
            replace()
        finally:
            self._sessions.resume()
