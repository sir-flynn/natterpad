"""Asks the helper that hears the keyboard key whether anything else was used. See activity_watch.py."""
import queue
import threading
import time
from collections.abc import Callable

_PATIENCE = 0.5  # seconds; the words wait meanwhile


def is_combination(name: str) -> bool:
    """Such as Ctrl+J. The desktop passes on only J then, so Ctrl looks like any other key that the user presses."""
    return "+" in name[1:-1]


class HelperOtherInput:
    """KeyboardKey lends its helper while the desktop passes the key on. Nothing is sent to it without watch()."""

    def __init__(self) -> None:
        self._send: Callable[[dict], None] | None = None
        self._watching = False
        self._number = 0
        self._answers: queue.SimpleQueue[tuple[int, float | None]] = queue.SimpleQueue()
        self._lock = threading.Lock()  # the helper can go at any moment

    def lend(self, send: Callable[[dict], None] | None) -> None:
        """None takes it back. What was watched before says nothing about a new one."""
        with self._lock:
            self._send, self._watching = send, False

    @property
    def works(self) -> bool:
        return self._send is not None

    def watch(self, seconds: float) -> None:
        with self._lock:
            if self._send:
                self._send({"watch": seconds})
                self._watching = True

    def last_used(self) -> float | None:
        with self._lock:
            if not self._watching:
                return None
            self._number += 1
            self._send({"others": self._number})
        found = self._wait_for(self._number)
        if found is None:
            self._watching = False  # it stays uncertain, so don't ask again
        return found

    def hear(self, number: int, at: float | None) -> None:
        self._answers.put((number, at))

    def _wait_for(self, wanted: int) -> float | None:
        deadline = time.monotonic() + _PATIENCE
        while self._watching:  # until the helper is taken back
            try:
                number, at = self._answers.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                return None
            if number == wanted:
                return at
        return None
