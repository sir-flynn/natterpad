"""Watches the talk and cancel keys directly, in case the keyboard hook misses them.

Windows can silently remove a low-level hook. GetAsyncKeyState still says whether those two
keys are down, and this never looks at any other key. The keyboard key is left out, so that
no other program can start the computer's own microphone.
"""
import logging
import time
from collections.abc import Callable

from .key_filter import KeyFilter

log = logging.getLogger(__name__)

_POLL_SECONDS = 0.02


class KeyPoll:
    def __init__(self, keys: KeyFilter, is_down: Callable[[int], bool], tick: Callable[[], int],
                 skip: Callable[[int], bool] = lambda _vk: False) -> None:
        self._keys = keys
        self._is_down = is_down
        self._tick = tick
        self._skip = skip
        self._seen: dict[int, bool] = {}

    def look(self) -> None:
        """Feed a change of the talk or cancel key into the filter. The first look only remembers."""
        time_ms = self._tick()
        watching = {vk for vk in self._keys.keypad_codes() if vk is not None}
        for vk in list(self._seen):
            if vk not in watching:
                del self._seen[vk]
        for vk in watching:
            if self._skip(vk):
                self._seen.pop(vk, None)
                continue
            down = bool(self._is_down(vk))
            was = self._seen.get(vk)
            self._seen[vk] = down
            if was is None or was == down:
                continue
            self._keys.handle(vk, down, time_ms)

    def run(self) -> None:
        while True:
            try:
                self.look()
            except Exception:
                log.exception("could not watch the talk key")
            time.sleep(_POLL_SECONDS)
