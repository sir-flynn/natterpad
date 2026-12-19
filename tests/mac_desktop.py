"""Helpers for the Mac tests: a window to type into, key presses as from a keyboard, and a pretend AU05."""
import ctypes
import json
import subprocess
import sys
import time
from pathlib import Path

import objc
import Quartz
from Foundation import NSDate, NSDictionary, NSRunLoop


def pump(seconds: float) -> None:
    """Wait while handling events, as macOS tells only a running event loop about window changes."""
    NSRunLoop.mainRunLoop().runUntilDate_(NSDate.dateWithTimeIntervalSinceNow_(seconds))


def press(code: int, down: bool, flags: int | None = None) -> None:
    """Enters where a real keyboard's keys do, unlike the keys that Natterpad types."""
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateHIDSystemState)
    event = Quartz.CGEventCreateKeyboardEvent(source, code, down)
    if flags is not None:
        Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def click(x: float, y: float) -> None:
    for kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
        event = Quartz.CGEventCreateMouseEvent(None, kind, (x, y), Quartz.kCGMouseButtonLeft)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


class TextBoxes:
    """The windows of mac_text_box.py, in their own process."""

    def __init__(self) -> None:
        self._app = subprocess.Popen([sys.executable, str(Path(__file__).with_name("mac_text_box.py"))],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def _ask(self, command: str) -> dict[str, str]:
        self._app.stdin.write(command + "\n")
        self._app.stdin.flush()
        return json.loads(self._app.stdout.readline())

    def focus(self, place: str) -> None:
        self._ask(f"focus {place}")
        pump(1)

    def read(self) -> dict[str, str]:
        """What the boxes hold once the text has stopped changing."""
        before = self._ask("read")
        while True:
            pump(0.7)
            now = self._ask("read")
            if now == before:
                return now
            before = now

    def close(self) -> None:
        self._app.stdin.close()
        self._app.wait()
        self._app.stdout.close()


def create_au05(source: str = "BlackHole2ch_UID") -> None:
    """A sound device with the keypad's name, which hears what is played to the virtual cable."""
    audio = ctypes.CDLL("/System/Library/Frameworks/CoreAudio.framework/CoreAudio")
    audio.AudioHardwareCreateAggregateDevice.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    description = NSDictionary.dictionaryWithDictionary_(
        {"uid": "natterpad-test-au05", "name": "AU05", "subdevices": [{"uid": source}], "master": source})
    device = ctypes.c_uint32()
    error = audio.AudioHardwareCreateAggregateDevice(objc.pyobjc_id(description), ctypes.byref(device))
    if error:
        raise OSError(f"cannot create the pretend AU05 (error {error})")
    time.sleep(2)
