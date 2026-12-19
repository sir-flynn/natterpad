"""Notices mouse clicks while a phrase is being typed.

Watching every mouse event could delay the pointer on the whole computer, so clicks are
polled instead, and only until the phrase has settled.
"""
import logging
import threading
import time
from collections.abc import Callable
from typing import Protocol

from ..config import RESUME_DELAY

log = logging.getLogger(__name__)


class WatchedFocus(Protocol):
    def window(self) -> str: ...

    def clicks_move_cursor(self) -> bool: ...


class Pointer(Protocol):
    def clicked(self) -> bool:
        """True if a button is down, or went down since the last call."""

    def window(self) -> str:
        """The window under the pointer, named as the focus names it."""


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

    def __init__(self, busy: Callable[[], bool], on_click: Callable[[], None], on_tick: Callable[[], None],
                 on_failure: Callable[[], None], focus: WatchedFocus, pointer: Pointer, poll_seconds: float) -> None:
        self._busy = busy
        self._on_click = on_click
        self._on_tick = on_tick
        self._on_failure = on_failure
        self._focus = focus
        self._pointer = pointer
        self._poll_seconds = poll_seconds
        self._wake = threading.Event()
        threading.Thread(target=self._run, name="phrase-watch", daemon=True).start()

    def wake(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while True:
            self._wake.wait()
            self._wake.clear()
            clicks = ClickFilter()
            self._safely(self._pointer.clicked)  # forget clicks from before the phrase
            while self._busy():
                if not self._safely(self._look, clicks):
                    self._safely(self._on_failure)
                time.sleep(self._poll_seconds)

    def _look(self, clicks: ClickFilter) -> None:
        clicked = self._pointer.clicked()
        under_pointer = self._pointer.window() if clicked else ""
        if clicks.moves_cursor(clicked, self._focus.window(), under_pointer, time.monotonic()):
            self._on_click()
        self._on_tick()

    @staticmethod
    def _safely(step: Callable, *arguments) -> bool:
        """False if it failed. One failure must not end the watch."""
        try:
            step(*arguments)
        except Exception as err:
            log.error("watching the phrase failed: %s", type(err).__name__)
            return False
        return True
