"""Types text into the focused window with SendInput, whatever the keyboard layout."""
import ctypes
import logging
import time
from itertools import takewhile

from ..desktop.typer import RememberingTyper
from .focus import WindowsFocus, held_modifiers, shift_held
from .strokes import Key, keys_for, wait_until_read
from .winapi import INPUT, INPUT_KEYBOARD, KEYBDINPUT, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, OWN_KEYS, user32

log = logging.getLogger(__name__)

_VK_BACK, _SCAN_BACK = 0x08, 0x0E
_VK_RETURN, _SCAN_RETURN = 0x0D, 0x1C
_VK_CONTROL, _SCAN_CONTROL = 0x11, 0x1D
_VK_SHIFT, _SCAN_SHIFT = 0x10, 0x2A
_MODIFIER_WAIT = 1.0


class Typer(RememberingTyper):
    def __init__(self) -> None:
        super().__init__(WindowsFocus())

    def _send_text(self, text: str) -> int:
        window = user32.GetForegroundWindow()
        rest = text
        while rest:
            keys = keys_for(rest)  # each time, as the user may have pressed Ctrl meanwhile
            shift = rest[0] in keys and keys[rest[0]].shift
            alike = [*takewhile(lambda key: key and key.shift == shift, map(keys.get, rest))]
            if not alike or shift:
                wait_until_read()
            if user32.GetForegroundWindow() != window:
                break  # the rest is for when the user comes back
            if not alike:
                _send(_tap(scan=ord(rest[0]), flags=KEYEVENTF_UNICODE))
            elif shift:
                if not _send_with_shift(alike, window):
                    continue
            else:
                _send(_taps(alike))
            rest = rest[len(alike) or 1:]
        return len(text) - len(rest)

    def _send_backspaces(self, count: int) -> None:
        _send([*_release_modifiers(), *_tap(_VK_BACK, _SCAN_BACK) * count])

    def _send_delete_word(self) -> None:
        _send([_key(_VK_CONTROL, _SCAN_CONTROL), *_tap(_VK_BACK, _SCAN_BACK),
               _key(_VK_CONTROL, _SCAN_CONTROL, KEYEVENTF_KEYUP)])

    def _send_enter(self) -> bool:
        """Never waits, because the user may be switching windows with Alt+Tab."""
        if held_modifiers() or shift_held():
            return False
        _send(_tap(_VK_RETURN, _SCAN_RETURN))
        return True


def _key(vk: int = 0, scan: int = 0, flags: int = 0) -> INPUT:
    event = INPUT(type=INPUT_KEYBOARD)
    event.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, dwExtraInfo=OWN_KEYS)
    return event


def _tap(vk: int = 0, scan: int = 0, flags: int = 0) -> list[INPUT]:
    return [_key(vk, scan, flags), _key(vk, scan, flags | KEYEVENTF_KEYUP)]


def _taps(keys: list[Key]) -> list[INPUT]:
    return [event for key in keys for event in _tap(key.vk, key.scan)]


def _send_with_shift(keys: list[Key], window: int) -> bool:
    """False if nothing was typed, as the user has changed window or pressed a key that would make a shortcut."""
    _send([_key(_VK_SHIFT, _SCAN_SHIFT)])
    try:
        wait_until_read()
        if held_modifiers() or user32.GetForegroundWindow() != window:
            return False
        _send(_taps(keys))
        wait_until_read()
        return True
    finally:
        _send([_key(_VK_SHIFT, _SCAN_SHIFT, KEYEVENTF_KEYUP)])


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
