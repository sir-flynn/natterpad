"""Puts text straight into the text box of Notepad in Windows 11.

It often fetches many key presses before it reads any, and then mixes up even real keys. This way it gets the
whole text at once, as when a program changes its own text box, and Undo still works.
"""
import ctypes
import logging
from ctypes import wintypes

from .focus import class_name
from .winapi import (
    EM_GETSEL, EM_REPLACESEL, EM_SETSEL, ERROR_TIMEOUT, ES_READONLY, GWL_STYLE, SMTO_NORMAL, user32,
)

log = logging.getLogger(__name__)

_CLASS = "RichEditD2DPT"
_WAIT_MS = 10_000  # it can be busy for a while just after it has started, and shows nothing meanwhile
_DONE, _LATE, _REFUSED = "done", "late", "refused"


def is_text_box(window: int | None) -> bool:
    return class_name(window) == _CLASS and not user32.GetWindowLongW(window, GWL_STYLE) & ES_READONLY


def insert(window: int, text: str) -> bool:
    """Type at the cursor. False if Windows does not allow it."""
    held = ctypes.create_unicode_buffer(text)  # until Windows has copied it
    return _ask(window, EM_REPLACESEL, True, ctypes.addressof(held)) != _REFUSED


def erase(window: int, count: int) -> bool:
    """Delete this many characters before the cursor. False if Windows does not allow it.

    Keys must never do this instead if it is only busy, as text that is inserted next would overtake them.
    """
    start, end = wintypes.DWORD(), wintypes.DWORD()
    answer = _ask(window, EM_GETSEL, ctypes.addressof(start), ctypes.addressof(end))
    if answer == _DONE:
        _ask(window, EM_SETSEL, max(0, end.value - count), end.value)
        insert(window, "")
    return answer != _REFUSED


def _ask(window: int, message: int, first: int, second: int) -> str:
    ctypes.set_last_error(0)
    if user32.SendMessageTimeoutW(window, message, first, second, SMTO_NORMAL, _WAIT_MS, None):
        return _DONE
    if ctypes.get_last_error() != ERROR_TIMEOUT:
        return _REFUSED
    log.warning("Notepad did not respond, so some typing may be missing")
    return _LATE
