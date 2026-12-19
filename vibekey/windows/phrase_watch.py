"""Notices mouse clicks while a phrase is being typed.

A mouse hook would delay every movement on the computer, so the buttons are polled
instead, and only until the phrase has settled.
"""
import threading
import time
from collections.abc import Callable

from .winapi import user32
from .window import window_under_pointer

_BUTTONS = (0x01, 0x02, 0x04)  # left, right, middle
_POLL_SECONDS = 0.01


def _clicked() -> bool:
    """True if a button is down, or went down since the last call."""
    return any([user32.GetAsyncKeyState(button) for button in _BUTTONS])


class PhraseWatch:
    """Runs on_tick and reports the window under each click, from wake() until busy() is False."""

    def __init__(self, busy: Callable[[], bool], on_click: Callable[[str], None],
                 on_tick: Callable[[], None]) -> None:
        self._busy = busy
        self._on_click = on_click
        self._on_tick = on_tick
        self._wake = threading.Event()
        threading.Thread(target=self._run, name="phrase-watch", daemon=True).start()

    def wake(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            _clicked()  # forget clicks from before the phrase
            while self._busy():
                if _clicked():
                    self._on_click(window_under_pointer())
                self._on_tick()
                time.sleep(_POLL_SECONDS)
