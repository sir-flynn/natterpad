"""Reads the battery level through hidraw. Needs the udev rule in deploy/."""
import os
import select
import time
from pathlib import Path

from ..battery import PRODUCT_ID, REPLY_SECONDS, REPORT_SIZE, USAGE_PAGE, VENDOR_ID, Battery, question, read_reply

_HIDRAW = Path("/sys/class/hidraw")
_DEVICE = f"HID_ID=0003:{VENDOR_ID:08X}:{PRODUCT_ID:08X}"
_DESCRIPTOR = b"\x06" + USAGE_PAGE.to_bytes(2, "little")  # opens with its usage page


def ask() -> Battery | None:
    """None if there is no answer, as when the keypad is asleep. Raises OSError without access."""
    path = _find(_HIDRAW)
    if path is None:
        return None
    handle = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        os.write(handle, question())
        deadline = time.monotonic() + REPLY_SECONDS
        while (left := deadline - time.monotonic()) > 0:
            if select.select([handle], [], [], left)[0] and (battery := read_reply(os.read(handle, REPORT_SIZE))):
                return battery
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
