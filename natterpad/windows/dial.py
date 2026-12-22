"""Makes each click of the keypad's dial move the cursor by a whole word.

The dial sends the arrow keys. The keyboard hook can't tell them from those of another keyboard, and raw input,
which can, comes too late to keep one back. So the arrow does its work, and is then turned into a word: one letter
back, and Ctrl with the arrow.

While Ulanzi Studio is open it may send the arrows itself, as it does with the talk key. Those come from no keyboard.
"""
import ctypes
import logging
import os
import threading
import time
from collections.abc import Callable
from ctypes import wintypes

from ..keypad_link import PRODUCT_ID, VENDOR_ID
from ..settings import get
from ..settings_watch import watch
from .focus import held_modifiers, shift_held
from .processes import is_running
from .typer import move_by_words
from .winapi import (
    EVENT_SYSTEM_FOREGROUND, HWND_MESSAGE, OWN_KEYS, PM_REMOVE, RAWINPUT, RAWINPUTDEVICE, RAWINPUTHEADER,
    RI_KEY_BREAK, RID_INPUT, RIDEV_INPUTSINK, RIDEV_REMOVE, RIDI_DEVICENAME, RIM_TYPEKEYBOARD, VK_LEFT, VK_RIGHT,
    WINEVENTPROC, WM_APP, WM_INPUT, user32,
)

log = logging.getLogger(__name__)

_KEYBOARDS = (0x01, 0x06)  # the usage page and usage
_KEYPAD = f"VID_{VENDOR_ID:04X}&PID_{PRODUCT_ID:04X}"
_STUDIO = "ulanzi"  # in the name of its program
_LOOK_AGAIN = 5.0  # seconds, as looking for that takes a few milliseconds
_FAILED = 0xFFFFFFFF
_CLICKS = {VK_LEFT: -1, VK_RIGHT: 1}


class Dial:
    """Windows reports every key of every keyboard to it, so it only listens while the dial is to move by words.

    It also stops while a window of Natterpad itself is in front, as the keyboard hook then misses the talk key.
    """

    def __init__(self, between_keys: Callable[[Callable[[], None]], bool]) -> None:
        """between_keys calls what it is given while nothing is being typed, or soon gives up."""
        self._between_keys = between_keys
        self._studio, self._looked_at = False, -_LOOK_AGAIN
        self._told: set[str] = set()

    def start(self) -> None:
        threading.Thread(target=self._run, name="dial", daemon=True).start()

    def _run(self) -> None:
        window = user32.CreateWindowExW(0, "Static", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None)
        watch(("dial",), [], lambda: bool(user32.PostMessageW(window, WM_APP, 0, 0)))  # it begins with a look
        in_front = WINEVENTPROC(lambda *_: user32.PostMessageW(window, WM_APP, 0, 0))
        if not user32.SetWinEventHook(EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND, None, in_front, 0, 0, 0):
            log.warning("the talk key may not work while a window of Natterpad is in front")
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            try:
                if message.message == WM_INPUT:
                    self._turned(message)
                elif message.message == WM_APP:
                    _listen(window, get("dial") == "word" and not _own_window_in_front())
            except Exception:
                log.exception("the dial could not move by a word")
            user32.DispatchMessageW(ctypes.byref(message))

    def _turned(self, message: wintypes.MSG) -> None:
        window = user32.GetForegroundWindow()
        clicks = self._read(message.lParam)
        if not clicks:
            return

        def move() -> None:
            """Take all the clicks there are by now at once, as their letters have all been moved by already."""
            total = clicks
            while user32.PeekMessageW(ctypes.byref(message), None, WM_INPUT, WM_INPUT, PM_REMOVE):
                total += self._read(message.lParam)
            if total and user32.GetForegroundWindow() == window and not (held_modifiers() or shift_held()):
                move_by_words(total)
        self._between_keys(move)

    def _read(self, handle: int) -> int:
        """-1 for a click to the left, 1 for one to the right, and 0 for anything else."""
        event = RAWINPUT()
        size = wintypes.UINT(ctypes.sizeof(event))
        if user32.GetRawInputData(handle, RID_INPUT, ctypes.byref(event), ctypes.byref(size),
                                  ctypes.sizeof(RAWINPUTHEADER)) == _FAILED or event.header.dwType != RIM_TYPEKEYBOARD:
            return 0
        key = event.keyboard
        if key.Flags & RI_KEY_BREAK or key.ExtraInformation == OWN_KEYS or key.VKey not in _CLICKS \
                or not self._is_dial(event.header.hDevice):
            return 0
        return _CLICKS[key.VKey]

    def _is_dial(self, device: int | None) -> bool:
        if device:
            return _is_keypad(device) and self._tell("the dial's clicks come from the keypad")
        if time.monotonic() - self._looked_at >= _LOOK_AGAIN:
            self._studio, self._looked_at = is_running(_STUDIO), time.monotonic()
        if self._studio:
            return self._tell("the dial's clicks come from a program, and Ulanzi Studio is open")
        self._tell("an arrow key came from a program, and Ulanzi Studio is not open")
        return False

    def _tell(self, what: str) -> bool:
        """In the log, once. Always True."""
        if what not in self._told:
            self._told.add(what)
            log.info(what)
        return True


def _own_window_in_front() -> bool:
    process = wintypes.DWORD()
    user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(process))
    return process.value == os.getpid()


def _listen(window: int, wanted: bool) -> None:
    device = RAWINPUTDEVICE(*_KEYBOARDS, *((RIDEV_INPUTSINK, window) if wanted else (RIDEV_REMOVE, None)))
    if not user32.RegisterRawInputDevices(ctypes.byref(device), 1, ctypes.sizeof(device)) and wanted:
        log.warning("the dial moves by letters (error %d)", ctypes.get_last_error())


def _is_keypad(device: int) -> bool:
    name = ctypes.create_unicode_buffer(512)
    size = wintypes.UINT(len(name))
    found = user32.GetRawInputDeviceInfoW(device, RIDI_DEVICENAME, name, ctypes.byref(size))
    return found != _FAILED and _KEYPAD in name.value.upper()
