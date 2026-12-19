"""Colours for the terminal, left out where they would not show."""
import ctypes
import os
import sys
from ctypes import wintypes
from enum import Enum

_SIMPLE = str.maketrans({"█": "#", "▄": "#", "─": "-", "·": "|"})
_ENABLE_VIRTUAL_TERMINAL = 0x0004
_STDOUT = -11


class _Style(Enum):
    """The artwork's colours. A mark brings its own background and a bar is never text, so both show on any."""
    MARK = "1;38;5;235;48;5;221"
    BAR = "38;5;64"
    STRONG = "1"
    QUIET = "2"


class Pen:
    """Adds the theme's colours to text, or nothing at all when colour is off."""

    def __init__(self, colour: bool) -> None:
        self._colour = colour

    def mark(self, text: str) -> str:
        """Highlighted, as corrected words are in the pop-up."""
        return self._paint(text, _Style.MARK)

    def bar(self, text: str) -> str:
        return self._paint(text, _Style.BAR)

    def strong(self, text: str) -> str:
        return self._paint(text, _Style.STRONG)

    def quiet(self, text: str) -> str:
        return self._paint(text, _Style.QUIET)

    def _paint(self, text: str, style: _Style) -> str:
        return f"\033[{style.value}m{text}\033[0m" if self._colour and text.strip() else text


def use_colour() -> bool:
    """False when the output is saved or piped, or the user asked for no colour."""
    if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb" or not sys.stdout.isatty():
        return False
    return sys.platform != "win32" or _enable_windows_colour()


def fit(text: str) -> str:
    """Swap the drawing characters for plain ones if the output can't show them."""
    try:
        text.encode(sys.stdout.encoding or "ascii")
    except UnicodeEncodeError:
        return text.translate(_SIMPLE)
    return text


def _enable_windows_colour() -> bool:
    """Older Windows consoles print colour codes as text until asked not to."""
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetStdHandle.restype = wintypes.HANDLE
    handle = wintypes.HANDLE(kernel32.GetStdHandle(_STDOUT))
    mode = wintypes.DWORD()
    if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        return False
    return bool(kernel32.SetConsoleMode(handle, mode.value | _ENABLE_VIRTUAL_TERMINAL))
