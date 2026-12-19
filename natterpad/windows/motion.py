"""Movement in the pop-up, unless the user has turned off animations in Windows."""
import ctypes
import time
from ctypes import wintypes

from .winapi import SPI_GETCLIENTAREAANIMATION, user32


class Motion:
    def __init__(self, seconds: float) -> None:
        self._seconds = seconds
        self._started = float("-inf")

    def start(self) -> None:
        self._started = time.monotonic() if _wanted() else float("-inf")

    @property
    def progress(self) -> float:
        """From 0 to 1. Fast at first, then gently to a stop."""
        return 1 - (1 - min(1.0, (time.monotonic() - self._started) / self._seconds)) ** 3


def _wanted() -> bool:
    wanted = wintypes.BOOL(True)
    user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(wanted), 0)
    return bool(wanted.value)
