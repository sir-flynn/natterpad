"""The keypad's settings interface, which the Mac app can't use yet."""
from collections.abc import Callable

from ..keypad_link import Answer


def exchange(_report: bytes, _read: Callable[[bytes], Answer | None]) -> Answer | None:
    raise OSError("the battery level is not on the Mac yet")
