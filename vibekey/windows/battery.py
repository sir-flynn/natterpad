"""Reads the battery level through Windows' HID support."""
import time

import hid

from ..battery import PRODUCT_ID, REPLY_SECONDS, REPORT_SIZE, USAGE_PAGE, VENDOR_ID, Battery, question, read_reply


def ask() -> Battery | None:
    """None if there is no answer, as when the keypad is asleep. Raises OSError without access."""
    path = next((entry["path"] for entry in hid.enumerate(VENDOR_ID, PRODUCT_ID)
                 if entry["usage_page"] == USAGE_PAGE), None)
    if path is None:
        return None
    device = hid.device()
    device.open_path(path)
    try:
        if device.write(question()) < 0:
            raise OSError("the keypad did not accept the question")
        deadline = time.monotonic() + REPLY_SECONDS
        while (left := deadline - time.monotonic()) > 0:
            report = device.read(REPORT_SIZE, max(1, int(left * 1000)))
            if battery := read_reply(bytes(report)):
                return battery
        return None
    finally:
        device.close()
