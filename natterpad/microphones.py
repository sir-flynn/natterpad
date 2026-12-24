"""The microphones that are connected, as each platform finds them, for the page on which one is chosen."""
from collections.abc import Callable

from .consent import Microphone

_present: Callable[[], list[Microphone]] = list
_look: Callable[[], None] = lambda: None


def provide(present: Callable[[], list[Microphone]], look: Callable[[], None] = lambda: None) -> None:
    """look asks for a fresh list, which present then returns a moment later. Neither may raise."""
    global _present, _look
    _present, _look = present, look


def present() -> list[Microphone]:
    return _present()


def look() -> None:
    _look()
