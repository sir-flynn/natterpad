"""How each character is typed: with its own key where the layout has one, otherwise as a Unicode character.

A program may fetch several key presses before it asks which characters they stand for. Windows remembers only
the newest Unicode character, so all of them would turn into that one. A real key can't be mistaken for another.
"""
import ctypes
import time

from .focus import class_name, held_modifiers, shift_held
from .winapi import GUITHREADINFO, SMTO_ABORTIFHUNG, WM_NULL, user32

_VK_CAPITAL = 0x14
_TO_CHARACTER, _TO_SCAN_CODE = 2, 0  # what MapVirtualKeyExW should look up
_COMPOSED = {0x04, 0x11, 0x12, 0x2A}  # Chinese, Japanese, Korean and Vietnamese, where keys may not type themselves
# Programs whose layout may not be the one that Windows reports: consoles, and Remote Desktop.
_OTHER_LAYOUTS = {"ConsoleWindowClass", "TscShellContainerClass"}
_PAUSE = 0.005
_BUSY_MS = 100  # the longest wait for a program that is busy


def plain_keys(text: str) -> dict[str, tuple[int, int]]:
    """The virtual key and scan code of each character that one key types by itself, just now."""
    thread = user32.GetWindowThreadProcessId(_focused(), None)
    layout = thread and user32.GetKeyboardLayout(thread)
    if (not layout or layout & 0x3FF in _COMPOSED or _keys_are_changed()
            or class_name(user32.GetForegroundWindow()) in _OTHER_LAYOUTS):
        return {}
    keys = {char: user32.VkKeyScanExW(char, layout) for char in set(text)}
    return {char: (vk, user32.MapVirtualKeyExW(vk, _TO_SCAN_CODE, layout)) for char, vk in keys.items()
            if 0 < vk <= 0xFF and _types(vk, layout, char)}


def _types(vk: int, layout: int, char: str) -> bool:
    """False for a dead key, and for one that types only a similar character, such as e for é."""
    # Windows gives the letter on a key as a capital, and marks a dead key with an extra bit.
    return user32.MapVirtualKeyExW(vk, _TO_CHARACTER, layout) in map(ord, {char, char.upper()[:1]})


def _focused() -> int | None:
    info = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    user32.GetGUIThreadInfo(0, ctypes.byref(info))
    return info.hwndFocus or info.hwndActive


def _keys_are_changed() -> bool:
    return bool(user32.GetKeyState(_VK_CAPITAL) & 1 or shift_held() or held_modifiers())


def wait_until_read() -> None:
    """Return once the focused program should have read the last Unicode character.

    It answers while it fetches its messages, which may be before it has read them. So it is asked again a
    moment later, when it can only answer if it has come back for more.
    """
    window = _focused()
    for _ in range(2):
        time.sleep(_PAUSE)
        if window:
            user32.SendMessageTimeoutW(window, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, _BUSY_MS, None)
