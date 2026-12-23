"""How the icon near the clock shows each state."""
from enum import Enum, auto
from typing import Protocol

from ..battery import Battery


class Look(Enum):
    """What the toad is doing: asleep, awake, calling, or wearing a warning. Or else how its keypad is."""
    BUSY = auto()
    READY = auto()
    LISTENING = auto()
    PROBLEM = auto()
    CHARGING = auto()
    EMPTY = auto()  # or nearly


def with_battery(look: Look, battery: Battery | None) -> Look:
    """Whatever the toad is doing is more important than the battery."""
    if look is not Look.READY or not battery:
        return look
    return Look.CHARGING if battery.charging else Look.EMPTY if battery.low else look


class Status(Protocol):
    """Where the app shows its state. Nothing here may raise."""

    def show(self, look: Look, text: str, notify: bool = False) -> None: ...

    def show_progress(self, text: str) -> None: ...

    def tell(self, text: str) -> None:
        """In a notification."""

    def ask(self) -> None:
        """Open the window with the question about another microphone."""

    def show_suggestions(self, count: int) -> None:
        """How many questions about names wait for the user."""

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
