"""Talks to the keypad's settings interface through hidraw. Needs the udev rule in deploy/."""
import os
import select
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ..keypad_link import PRODUCT_ID, REPLY_SECONDS, REPORT_SIZE, USAGE_PAGE, VENDOR_ID, Answer

_HIDRAW = Path("/sys/class/hidraw")
_DEVICE = f"HID_ID=0003:{VENDOR_ID:08X}:{PRODUCT_ID:08X}"
_DESCRIPTOR = b"\x06" + USAGE_PAGE.to_bytes(2, "little")  # opens with its usage page
_one_at_a_time = threading.Lock()  # the battery and the lights are asked about from different threads


def exchange(report: bytes, read: Callable[[bytes], Answer | None]) -> Answer | None:
    with _one_at_a_time:
        return _exchange(report, read)


def is_connected() -> bool:
    return _find(_HIDRAW) is not None


def _exchange(report: bytes, read: Callable[[bytes], Answer | None]) -> Answer | None:
    path = _find(_HIDRAW)
    if path is None:
        return None
    handle = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        os.write(handle, report)
        deadline = time.monotonic() + REPLY_SECONDS
        while (left := deadline - time.monotonic()) > 0:
            if select.select([handle], [], [], left)[0] and (answer := read(os.read(handle, REPORT_SIZE))):
                return answer
        return None
    finally:
        os.close(handle)


def _find(folder: Path) -> Path | None:
    """The keypad's settings interface. Its other one is the keyboard."""
    for entry in sorted(folder.glob("hidraw*")):
        try:
            ours = _DEVICE in (entry / "device/uevent").read_text().splitlines()
            if ours and (entry / "device/report_descriptor").read_bytes().startswith(_DESCRIPTOR):
                return Path("/dev", entry.name)
        except OSError:
            continue  # unplugged while looking
    return None
