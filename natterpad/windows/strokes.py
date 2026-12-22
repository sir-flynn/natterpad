"""How each character is typed: with its own key where the layout has one, otherwise as a Unicode character.

A program may fetch several key presses before it asks which characters they stand for. Windows remembers only
the newest Unicode character, so all of them would turn into that one. A real key can't be mistaken for another,
though its letter may come out small, as Shift has been let go by then.
"""
import ctypes
import threading
import time
from typing import NamedTuple

from .focus import class_name, focused_control, held_modifiers, shift_held
from .winapi import SMTO_ABORTIFHUNG, WM_NULL, user32

_VK_CAPITAL = 0x14
_VK_SHIFT = 0x10
_TO_SCAN_CODE = 0  # what MapVirtualKeyExW should look up
_KEEP_STATE = 4  # so that ToUnicodeEx doesn't disturb a dead key that the user has pressed
_COMPOSED = {0x04, 0x11, 0x12, 0x2A}  # Chinese, Japanese, Korean and Vietnamese, where keys may not type themselves
# Programs whose layout may not be the one that Windows reports: consoles, and Remote Desktop.
_OTHER_LAYOUTS = {"ConsoleWindowClass", "TscShellContainerClass"}
_PAUSE = 0.005
_BUSY_MS = 100  # the longest wait for a program that is busy


class Key(NamedTuple):
    vk: int
    scan: int
    shift: bool


def keys_for(text: str) -> dict[str, Key]:
    """The key of each character that the layout has one for, alone or with Shift. None while others are held."""
    thread = user32.GetWindowThreadProcessId(focused_control(), None)
    layout = thread and user32.GetKeyboardLayout(thread)
    if (not layout or layout & 0x3FF in _COMPOSED or _keys_are_changed()
            or class_name(user32.GetForegroundWindow()) in _OTHER_LAYOUTS):
        return {}
    keys = {}
    for char in set(text):
        found = user32.VkKeyScanExW(char, layout)
        vk, shift = found & 0xFF, found >> 8
        if shift in (0, 1) and _types(vk, shift, layout, char):
            keys[char] = Key(vk, user32.MapVirtualKeyExW(vk, _TO_SCAN_CODE, layout), bool(shift))
    return keys


def _types(vk: int, shift: int, layout: int, char: str) -> bool:
    """False for a dead key, and for one that types only a similar character, such as e for é."""
    state = (ctypes.c_ubyte * 256)()
    state[_VK_SHIFT] = 0x80 * shift
    typed = ctypes.create_unicode_buffer(8)
    count = user32.ToUnicodeEx(vk, 0, state, typed, len(typed), _KEEP_STATE, layout)
    return count == 1 and typed.value == char


def _keys_are_changed() -> bool:
    return bool(shift_held() or held_modifiers() or _caps_lock_is_on())


def _caps_lock_is_on() -> bool:
    """Asked in a new thread, as Windows tells one that has had windows only what those have seen."""
    states: list[int] = []
    thread = threading.Thread(target=lambda: states.append(user32.GetKeyState(_VK_CAPITAL)))
    thread.start()
    thread.join()
    return bool(states[0] & 1)


def wait_until_read() -> None:
    """Return once the focused program should have read the last Unicode character.

    It answers while it fetches its messages, which may be before it has read them. So it is asked again a
    moment later, when it can only answer if it has come back for more.
    """
    window = focused_control()
    for _ in range(2):
        time.sleep(_PAUSE)
        if window:
            user32.SendMessageTimeoutW(window, WM_NULL, 0, 0, SMTO_ABORTIFHUNG, _BUSY_MS, None)
