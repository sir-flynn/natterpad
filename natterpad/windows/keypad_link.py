"""Talks to the keypad's settings interface through Windows' HID support."""
import threading
import time
from collections.abc import Callable

import hid

from ..keypad_link import PRODUCT_ID, REPLY_SECONDS, REPORT_SIZE, USAGE_PAGE, VENDOR_ID, Answer

_one_at_a_time = threading.Lock()  # the battery and the lights are asked about from different threads


def exchange(report: bytes, read: Callable[[bytes], Answer | None]) -> Answer | None:
    with _one_at_a_time:
        return _exchange(report, read)


def is_connected() -> bool:
    return bool(hid.enumerate(VENDOR_ID, PRODUCT_ID))


def _exchange(report: bytes, read: Callable[[bytes], Answer | None]) -> Answer | None:
    path = next((entry["path"] for entry in hid.enumerate(VENDOR_ID, PRODUCT_ID)
                 if entry["usage_page"] == USAGE_PAGE), None)
    if path is None:
        return None
    device = hid.device()
    device.open_path(path)
    try:
        if device.write(report) < 0:
            raise OSError("the keypad did not accept the message")
        deadline = time.monotonic() + REPLY_SECONDS
        while (left := deadline - time.monotonic()) > 0:
            answer = read(bytes(device.read(REPORT_SIZE, max(1, int(left * 1000)))))
            if answer:
                return answer
        return None
    finally:
        device.close()
