"""Types text into the focused window with SendInput, whatever the keyboard layout."""
import ctypes
import logging
import time
from itertools import takewhile

from ..desktop.typer import RememberingTyper
from .focus import WindowsFocus, focused_control, held_modifiers, shift_held
from .strokes import Key, keys_for, wait_until_read
from .text_box import erase, insert, is_text_box
from .winapi import (
    INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, OWN_KEYS, VK_LEFT,
    VK_RIGHT, user32,
)

log = logging.getLogger(__name__)

_VK_BACK, _SCAN_BACK = 0x08, 0x0E
_VK_RETURN, _SCAN_RETURN = 0x0D, 0x1C
_VK_CONTROL, _SCAN_CONTROL = 0x11, 0x1D
_VK_SHIFT, _SCAN_SHIFT = 0x10, 0x2A
_ARROW_SCANS = {VK_LEFT: 0x4B, VK_RIGHT: 0x4D}
_MODIFIER_WAIT = 1.0


class Typer(RememberingTyper):
    def __init__(self) -> None:
        super().__init__(WindowsFocus())

    def _send_text(self, text: str) -> int:
        window, control = user32.GetForegroundWindow(), focused_control()
        if is_text_box(control):
            wait_until_read()  # it must be done with any keys that were sent before
            if insert(control, text):
                return len(text)
        rest = text
        while rest:
            keys = keys_for(rest)  # each time, as the user may have pressed Ctrl meanwhile
            known = [*takewhile(bool, map(keys.get, rest))]
            if not known:
                wait_until_read()
            if user32.GetForegroundWindow() != window:
                break  # the rest is for when the user comes back
            _send([event for key in known for event in _press(key)]
                  or _tap(scan=ord(rest[0]), flags=KEYEVENTF_UNICODE))
            rest = rest[len(known) or 1:]
        return len(text) - len(rest)

    def _send_backspaces(self, count: int) -> None:
        control = focused_control()
        if is_text_box(control):
            wait_until_read()
            if erase(control, count):
                return
        _send([*_release_modifiers(), *_tap(_VK_BACK, _SCAN_BACK) * count])

    def _send_delete_word(self) -> None:
        _send([_key(_VK_CONTROL, _SCAN_CONTROL), *_tap(_VK_BACK, _SCAN_BACK),
               _key(_VK_CONTROL, _SCAN_CONTROL, KEYEVENTF_KEYUP)])

    def _send_new_line(self) -> bool:
        window = user32.GetForegroundWindow()
        wait_until_read()  # characters that were sent before must not turn into this key
        if held_modifiers() or shift_held() or user32.GetForegroundWindow() != window:
            return False
        _send(_press(Key(_VK_RETURN, _SCAN_RETURN, shift=True)))
        return True

    def _send_enter(self) -> bool:
        """Never waits, because the user may be switching windows with Alt+Tab."""
        if held_modifiers() or shift_held():
            return False
        _send(_tap(_VK_RETURN, _SCAN_RETURN))
        return True


def move_by_words(count: int) -> None:
    """Make words of the letters that the arrow keys have just moved by. Less than 0 is to the left."""
    arrow, back = (VK_LEFT, VK_RIGHT) if count < 0 else (VK_RIGHT, VK_LEFT)
    _send([*_arrow(back) * abs(count), _key(_VK_CONTROL, _SCAN_CONTROL), *_arrow(arrow) * abs(count),
           _key(_VK_CONTROL, _SCAN_CONTROL, KEYEVENTF_KEYUP)])


def _arrow(vk: int) -> list[INPUT]:
    return _tap(vk, _ARROW_SCANS[vk], KEYEVENTF_EXTENDEDKEY)


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    event = INPUT(type=INPUT_KEYBOARD)
    event.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, dwExtraInfo=OWN_KEYS)
    return event


def _tap(vk: int = 0, scan: int = 0, flags: int = 0) -> list[INPUT]:
    return [_key(vk, scan, flags), _key(vk, scan, flags | KEYEVENTF_KEYUP)]


def _press(key: Key) -> list[INPUT]:
    """With its own Shift, sent in the same call as the key, so that it can never change one of the user's."""
    if not key.shift:
        return _tap(key.vk, key.scan)
    return [_key(_VK_SHIFT, _SCAN_SHIFT), *_tap(key.vk, key.scan), _key(_VK_SHIFT, _SCAN_SHIFT, KEYEVENTF_KEYUP)]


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
