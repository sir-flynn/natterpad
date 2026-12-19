"""The keypad's battery level, which the Mac app can't read yet."""
from ..battery import Battery


def ask() -> Battery | None:
    raise OSError("the battery level is not on the Mac yet")
