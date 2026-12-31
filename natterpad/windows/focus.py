"""The focused window, and the one under the mouse pointer."""
import ctypes
import time
from ctypes import wintypes
from pathlib import PureWindowsPath

from ..email_place import is_email
from .winapi import GA_ROOT, GUITHREADINFO, PROCESS_QUERY_LIMITED_INFORMATION, kernel32, user32

_TERMINAL_CLASSES = {
    "CASCADIA_HOSTING_WINDOW_CLASS",  # Windows Terminal
    "ConsoleWindowClass",
    "mintty",  # Git Bash
    "kitty",
    "org.wezfurlong.wezterm",
}
_MODIFIERS = (0x11, 0x12, 0x5B, 0x5C)  # Ctrl, Alt and the Windows keys
_VK_SHIFT = 0x10
_BUTTONS = (0x01, 0x02, 0x04)  # left, right, middle
_DOWN = 0x8000


class WindowsFocus:
    """What Windows reports about the focused window."""

    def window(self) -> str:
        """An identity which stays the same when the window's title changes."""
        return _identity(user32.GetForegroundWindow())

    def in_email(self) -> bool:
        window = user32.GetForegroundWindow()
        title = ctypes.create_unicode_buffer(512)
        user32.GetWindowTextW(window, title, len(title))
        return is_email(_program(window), title.value)

    def place(self) -> tuple[str, str]:
        return "", ""  # writing styles don't work here yet

    def text_box(self) -> str:
        return ""

    def last_activity(self) -> float | None:
        """Only held modifiers. The keyboard hook and PhraseWatch report other keys and clicks."""
        return time.monotonic() if held_modifiers() else None

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        return not self.is_terminal(self.window())

    def is_terminal(self, window: str) -> bool:
        return class_name(int(window or 0)) in _TERMINAL_CLASSES


class MousePointer:
    def clicked(self) -> bool:
        """True if a button is down, or went down since the last call."""
        return any([user32.GetAsyncKeyState(button) for button in _BUTTONS])

    def window(self) -> str:
        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        return _identity(user32.GetAncestor(user32.WindowFromPoint(point), GA_ROOT))


def focused_control() -> int | None:
    """The part of the window that gets the keys."""
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    user32.GetGUIThreadInfo(0, ctypes.byref(info))
    return info.hwndFocus or info.hwndActive


def class_name(window: int | None) -> str:
    name = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(window, name, len(name))
    return name.value


def _program(window: int | None) -> str:
    """The name of the program's file, without .exe. Empty if Windows doesn't say."""
    number = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(number))
    process = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, number)
    if not process:
        return ""
    path = ctypes.create_unicode_buffer(1024)
    kernel32.QueryFullProcessImageNameW(process, 0, path, ctypes.byref(wintypes.DWORD(len(path))))
    kernel32.CloseHandle(process)
    return PureWindowsPath(path.value).stem


def held_modifiers() -> list[int]:
    """Keys that would turn Backspace into another command."""
    return [key for key in _MODIFIERS if user32.GetAsyncKeyState(key) & _DOWN]


def shift_held() -> bool:
    return bool(user32.GetAsyncKeyState(_VK_SHIFT) & _DOWN)


def _identity(handle: int | None) -> str:
    return str(handle or 0)  # never empty, so a phrase is always tied to what was focused
