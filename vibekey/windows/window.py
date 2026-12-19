"""The focused window."""
import ctypes
from ctypes import wintypes

from .winapi import GA_ROOT, user32

_TERMINAL_CLASSES = {
    "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
    "ConsoleWindowClass",
    "mintty",  # Git Bash
    "org.wezfurlong.wezterm",
}


def focused_window() -> str:
    """An identity that stays the same when the title changes. Empty while nothing is focused."""
    return _identity(user32.GetForegroundWindow())


def window_under_pointer() -> str:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return _identity(user32.GetAncestor(user32.WindowFromPoint(point), GA_ROOT))


def _identity(handle: int | None) -> str:
    return str(handle or "")


def is_terminal(window: str) -> bool:
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(int(window or 0), name, len(name))
    return name.value in _TERMINAL_CLASSES
