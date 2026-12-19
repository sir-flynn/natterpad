"""Looks for a newer release about once a day, between phrases, unless the `updates` setting is off."""
import logging
import threading
import time
from collections.abc import Callable

from ..settings import is_on
from ..settings_watch import values, watch
from ..version import CURRENT, Version
from .errors import Unreachable, UpdateError
from .releases import can_update, find_newer
from .state import State, load, save

log = logging.getLogger(__name__)

_SETTINGS = ("updates",)
_START_DELAY = 120.0  # leaves the start of the app, and of the computer, in peace
_EVERY = 24 * 3600.0
_RETRY = 3600.0  # after no answer
_POLL = 600.0  # the computer may have slept, so a long wait can't be trusted


class UpdateMonitor:
    """found is called with a newer version, and whether the user has yet to be told about it."""

    def __init__(self, wait_until_idle: Callable[[], None], found: Callable[[Version, bool], None]) -> None:
        self._wait_until_idle = wait_until_idle
        self._found = found
        self._changed = threading.Event()
        self._retry_at = 0.0

    def start(self) -> None:
        if not can_update():
            log.info("this copy has no key for updates, so it doesn't look for any")
            return
        watch(_SETTINGS, values(_SETTINGS), self._setting_changed)
        threading.Thread(target=self._run, name="updates", daemon=True).start()

    def _setting_changed(self) -> bool:
        self._changed.set()
        return True

    def _run(self) -> None:
        told = load().told
        if told and told > CURRENT and is_on("updates"):
            self._found(told, False)
        time.sleep(_START_DELAY)
        while True:
            try:
                self.look()
            except Exception as err:
                log.warning("the update check failed: %s", type(err).__name__)
                self._retry_at = time.monotonic() + _RETRY
            self._changed.wait(_POLL)
            self._changed.clear()

    def look(self) -> None:
        state = load()
        due = not 0 <= time.time() - state.checked < _EVERY  # a date in the future is a clock that was wrong
        if not is_on("updates") or not due or time.monotonic() < self._retry_at:
            return
        self._wait_until_idle()
        try:
            release = find_newer()
        except Unreachable as err:
            log.debug("no update check: %s", err)
            self._retry_at = time.monotonic() + _RETRY
            return
        except UpdateError as err:
            log.warning("the update check failed: %s", err)
            release = None
        save(State(time.time(), state.told))
        if release:
            self._wait_until_idle()
            self._found(release.version, release.version != state.told)
            save(State(time.time(), release.version))
