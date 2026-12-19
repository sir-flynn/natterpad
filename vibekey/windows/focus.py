"""The focused window, and the one under the mouse pointer."""
import ctypes
from ctypes import wintypes

from .winapi import GA_ROOT, user32

_TERMINAL_CLASSES = {
    "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
    "ConsoleWindowClass",
    "mintty",  # Git Bash
    "kitty",
    "org.wezfurlong.wezterm",
}


class WindowsFocus:
    """What Windows reports about the focused window."""

    def window(self) -> str:
        """An identity which stays the same when the window's title changes."""
        return _identity(user32.GetForegroundWindow())

    def last_activity(self) -> None:
        """Not needed: the keyboard hook and PhraseWatch report every key and click themselves."""

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        return not is_terminal(self.window())


def window_under_pointer() -> str:
    point = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(point))
    return _identity(user32.GetAncestor(user32.WindowFromPoint(point), GA_ROOT))


def is_terminal(window: str) -> bool:
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(int(window or 0), name, len(name))
    return name.value in _TERMINAL_CLASSES


def _identity(handle: int | None) -> str:
    return str(handle or "")
