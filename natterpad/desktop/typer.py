"""Typing that remembers its own words, for apps where no key reliably deletes one."""
import threading
from abc import ABC, abstractmethod
from typing import Protocol

from ..cleanup import drop_last_word
from .text import typeable


class TerminalFocus(Protocol):
    def window(self) -> str | None: ...

    def is_terminal(self, window: str | None) -> bool: ...


class RememberingTyper(ABC):
    """Remembers its own text since the last disturbance, to delete exact words in terminals.

    Terminals pass the delete-word key on to whatever runs inside, and shells disagree about it.
    """

    typeable = staticmethod(typeable)

    def __init__(self, focus: TerminalFocus) -> None:
        self._lock = threading.Lock()
        self._typed = ""
        self._window: str | None = ""
        self._focus = focus

    @abstractmethod
    def _send_text(self, text: str) -> int:
        """How many characters were sent."""

    @abstractmethod
    def _send_backspaces(self, count: int) -> None: ...

    @abstractmethod
    def _send_delete_word(self) -> None: ...

    @abstractmethod
    def _send_new_line(self) -> bool:
        """False if a held key is in the way, and nothing was sent."""

    @abstractmethod
    def _send_enter(self) -> bool:
        """False if a held key is in the way, and nothing was sent."""

    def type(self, text: str) -> int:
        text = typeable(text)
        with self._lock:
            self._follow_window()
            sent = self._send_text(text)
            self._typed += text[:sent]
            return sent

    def backspace(self, count: int) -> None:
        with self._lock:
            self._follow_window()
            self._backspace(count)

    def delete_word(self) -> None:
        with self._lock:
            self._follow_window()
            remaining, word = drop_last_word(self._typed)
            if word and self._focus.is_terminal(self._window):
                self._backspace(len(word))
                return
            self._typed = remaining
            self._send_delete_word()

    def new_line(self) -> bool:
        with self._lock:
            sent = self._send_new_line()
            if sent:
                self._typed = ""
            return sent

    def enter(self) -> bool:
        with self._lock:
            sent = self._send_enter()
            if sent:
                self._typed = ""
            return sent

    def forget(self) -> None:
        """The cursor may have moved, so earlier text is no longer known to be before it."""
        with self._lock:
            self._typed = ""

    def _follow_window(self) -> None:
        window = self._focus.window()
        if window is None or window != self._window:
            self._window = window
            self._typed = ""

    def _backspace(self, count: int) -> None:
        self._typed = self._typed[:max(0, len(self._typed) - count)]
        self._send_backspaces(count)
