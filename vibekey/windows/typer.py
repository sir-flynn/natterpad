"""Types text into the focused window with SendInput, whatever the keyboard layout."""
import ctypes
import logging
import threading
import time

from ..cleanup import drop_last_word
from .focus import WindowsFocus, held_modifiers, is_terminal
from .text import typeable
from .winapi import (
    INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, user32,
)

log = logging.getLogger(__name__)

_VK_BACK, _SCAN_BACK = 0x08, 0x0E
_VK_CONTROL, _SCAN_CONTROL = 0x11, 0x1D
_VK_SHIFT = 0x10
_LEFT, _RIGHT = (0x25, 0x4B), (0x27, 0x4D)  # virtual key and scan code
_MODIFIER_WAIT = 1.0


class Typer:
    """Remembers its own text since the last disturbance, to delete exact words in terminals.

    Terminals pass Ctrl+Backspace on to whatever runs inside, and shells disagree about it.
    """

    typeable = staticmethod(typeable)

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._typed = ""  # before the cursor
        self._after = ""  # after it, while a correction is made
        self._window = ""
        self._focus = WindowsFocus()

    def type(self, text: str) -> None:
        text = typeable(text)
        with self._lock:
            self._follow_window()
            self._typed += text
            _send([event for char in text for event in _tap(scan=ord(char), flags=KEYEVENTF_UNICODE)])

    def backspace(self, count: int) -> None:
        with self._lock:
            self._follow_window()
            self._backspace(count)

    def move(self, count: int) -> None:
        with self._lock:
            self._follow_window()
            self._track_move(count)
            key = _RIGHT if count > 0 else _LEFT
            release = [*_release_modifiers(), _key(_VK_SHIFT, flags=KEYEVENTF_KEYUP)]  # Shift would select
            _send([*release, *_tap(*key, flags=KEYEVENTF_EXTENDEDKEY) * abs(count)])

    def delete_word(self) -> None:
        with self._lock:
            self._follow_window()
            remaining, word = drop_last_word(self._typed)
            if word and is_terminal(self._window):
                self._backspace(len(word))
                return
            self._typed = remaining
            _send([_key(_VK_CONTROL, _SCAN_CONTROL), *_tap(_VK_BACK, _SCAN_BACK),
                   _key(_VK_CONTROL, _SCAN_CONTROL, KEYEVENTF_KEYUP)])

    def forget(self) -> None:
        """The cursor may have moved, so earlier text is no longer known to be before it."""
        with self._lock:
            self._typed = self._after = ""

    def _track_move(self, count: int) -> None:
        if count > len(self._after) or -count > len(self._typed):
            self._typed = self._after = ""  # past the text that is known
            return
        whole, cursor = self._typed + self._after, len(self._typed) + count
        self._typed, self._after = whole[:cursor], whole[cursor:]

    def _follow_window(self) -> None:
        window = self._focus.window()
        if window != self._window:
            self._window = window
            self._typed = self._after = ""

    def _backspace(self, count: int) -> None:
        self._typed = self._typed[:max(0, len(self._typed) - count)]
        _send([*_release_modifiers(), *_tap(_VK_BACK, _SCAN_BACK) * count])


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    event = INPUT(type=INPUT_KEYBOARD)
    event.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags)
    return event


def _tap(vk: int = 0, scan: int = 0, flags: int = 0) -> list[INPUT]:
    return [_key(vk, scan, flags), _key(vk, scan, flags | KEYEVENTF_KEYUP)]


def _release_modifiers() -> list[INPUT]:
    """Ctrl+Backspace would delete whole words, so wait for Ctrl to be let go, then let go of it."""
    deadline = time.monotonic() + _MODIFIER_WAIT
    while (held := held_modifiers()) and time.monotonic() < deadline:
        time.sleep(0.01)
    return [_key(vk, flags=KEYEVENTF_KEYUP) for vk in held]


def _send(events: list[INPUT]) -> None:
    """One call for all events, so the user's own keys cannot land in between."""
    if not events:
        return
    sent = user32.SendInput(len(events), (INPUT * len(events))(*events), ctypes.sizeof(INPUT))
    if sent != len(events):
        log.warning("Windows accepted %d of %d key events (error %d)", sent, len(events), ctypes.get_last_error())
