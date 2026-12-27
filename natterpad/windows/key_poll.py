"""Watches the talk and cancel keys directly, in case the keyboard hook misses them.

Windows can silently remove a low-level hook. GetAsyncKeyState still says whether those two
keys are down, and this never looks at any other key. The keyboard key is left out, so that
no other program can start the computer's own microphone.

The hook is put back every so often as a backstop, and at once if this watch sees a press or
release that the hook did not deliver.
"""
import logging
import time
from collections.abc import Callable

from .key_filter import KeyFilter

log = logging.getLogger(__name__)

_POLL_SECONDS = 0.02
HOOK_RENEW_MS = 30_000  # gentle backstop; a healthy hook is left alone


class HookKeeper:
    """Puts the keyboard hook back on a slow timer, or at once when a key was missed."""

    def __init__(self, install: Callable[[], None], renew_ms: int = HOOK_RENEW_MS) -> None:
        self._install = install
        self.renew_ms = renew_ms
        self.installs = 0

    def install(self) -> None:
        self._install()
        self.installs += 1

    def due(self, elapsed_ms: int) -> bool:
        """True when the gentle backstop should run. One second is never enough."""
        return elapsed_ms >= self.renew_ms

    def missed(self) -> None:
        """The watch saw a talk or cancel key that the hook did not deliver."""
        self.install()
        log.warning("the keyboard hook appeared dropped and was reinstalled on demand")


class KeyPoll:
    def __init__(self, keys: KeyFilter, is_down: Callable[[int], bool], tick: Callable[[], int],
                 skip: Callable[[int], bool] = lambda _vk: False,
                 on_missed: Callable[[], None] = lambda: None) -> None:
        self._keys = keys
        self._is_down = is_down
        self._tick = tick
        self._skip = skip
        self._on_missed = on_missed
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
            missed = self._keys.held(vk) != down
            self._keys.handle(vk, down, time_ms)
            if missed:
                self._on_missed()

    def run(self) -> None:
        while True:
            try:
                self.look()
            except Exception:
                log.exception("could not watch the talk key")
            time.sleep(_POLL_SECONDS)
