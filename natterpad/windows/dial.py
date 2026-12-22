"""Makes each click of the keypad's dial move the cursor by a whole word.

The dial sends the arrow keys. The keyboard hook can't tell them from those of another keyboard, and raw input,
which can, comes too late to keep one back. So the arrow does its work, and is then turned into a word: one letter
back, and Ctrl with the arrow.
"""
import ctypes
import logging
import threading
from ctypes import wintypes

from ..keypad_link import PRODUCT_ID, VENDOR_ID
from ..settings import get
from .focus import held_modifiers, shift_held
from .typer import move_by_word
from .winapi import (
    HWND_MESSAGE, OWN_KEYS, RAWINPUT, RAWINPUTDEVICE, RAWINPUTHEADER, RI_KEY_BREAK, RID_INPUT, RIDEV_INPUTSINK,
    RIDI_DEVICENAME, RIM_TYPEKEYBOARD, VK_LEFT, VK_RIGHT, WM_INPUT, user32,
)

log = logging.getLogger(__name__)

_KEYBOARDS = (0x01, 0x06)  # the usage page and usage
_KEYPAD = f"VID_{VENDOR_ID:04X}&PID_{PRODUCT_ID:04X}"
_FAILED = 0xFFFFFFFF


class Dial:
    def start(self) -> None:
        threading.Thread(target=self._run, name="dial", daemon=True).start()

    def _run(self) -> None:
        window = user32.CreateWindowExW(0, "Static", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        wanted = RAWINPUTDEVICE(*_KEYBOARDS, RIDEV_INPUTSINK, window)
        if not user32.RegisterRawInputDevices(ctypes.byref(wanted), 1, ctypes.sizeof(wanted)):
            log.warning("the dial moves by letters (error %d)", ctypes.get_last_error())
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == WM_INPUT:
                try:
                    self._on_input(message.lParam)
                except Exception:
                    log.exception("the dial could not move by a word")
            user32.DispatchMessageW(ctypes.byref(message))

    def _on_input(self, handle: int) -> None:
        event = RAWINPUT()
        size = wintypes.UINT(ctypes.sizeof(event))
        if user32.GetRawInputData(handle, RID_INPUT, ctypes.byref(event), ctypes.byref(size),
                                  ctypes.sizeof(RAWINPUTHEADER)) == _FAILED:
            return
        key = event.keyboard
        if event.header.dwType == RIM_TYPEKEYBOARD and key.Flags & RI_KEY_BREAK and key.VKey in (VK_LEFT, VK_RIGHT) \
                and key.ExtraInformation != OWN_KEYS and _is_keypad(event.header.hDevice) and get("dial") == "word" \
                and not (held_modifiers() or shift_held()):
            move_by_word(key.VKey)


def _is_keypad(device: int | None) -> bool:
    """False for keys that a program sent, which come from no device."""
    name = ctypes.create_unicode_buffer(512)
    size = wintypes.UINT(len(name))
    found = user32.GetRawInputDeviceInfoW(device, RIDI_DEVICENAME, name, ctypes.byref(size))
    return found != _FAILED and _KEYPAD in name.value.upper()
