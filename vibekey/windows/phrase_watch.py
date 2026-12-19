"""Notices mouse clicks while a phrase is being typed.

A mouse hook would delay every movement on the computer, so the buttons are polled
instead, and only until the phrase has settled.
"""
import threading
import time
from collections.abc import Callable

from ..config import RESUME_DELAY
from .focus import WindowsFocus, window_under_pointer
from .winapi import user32

_BUTTONS = (0x01, 0x02, 0x04)  # left, right, middle
_POLL_SECONDS = 0.01


def _clicked() -> bool:
    """True if a button is down, or went down since the last call."""
    return any([user32.GetAsyncKeyState(button) for button in _BUTTONS])


class ClickFilter:
    """Tells a click inside the window in use from one that switches windows."""

    def __init__(self) -> None:
        self._window: str | None = None
        self._since = 0.0

    def moves_cursor(self, clicked: bool, window: str, pointer: str, now: float) -> bool:
        if window != self._window:
            self._since = now if self._window is not None else 0.0
            self._window = window
        return clicked and pointer == window and now - self._since > RESUME_DELAY


class PhraseWatch:
    """Runs on_tick and reports clicks, from wake() until busy() is False."""

    def __init__(self, busy: Callable[[], bool], on_click: Callable[[], None],
                 on_tick: Callable[[], None]) -> None:
        self._busy = busy
        self._on_click = on_click
        self._on_tick = on_tick
        self._focus = WindowsFocus()
        self._wake = threading.Event()
        threading.Thread(target=self._run, name="phrase-watch", daemon=True).start()

    def wake(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            _clicked()  # forget clicks from before the phrase
            clicks = ClickFilter()
            while self._busy():
                if clicks.moves_cursor(_clicked(), self._focus.window(), window_under_pointer(), time.monotonic()):
                    self._on_click()
                self._on_tick()
                time.sleep(_POLL_SECONDS)
