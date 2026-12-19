"""How the icon near the clock shows each state."""
from enum import Enum, auto
from typing import Protocol


class Look(Enum):
    """What the toad is doing: asleep, awake, calling, or wearing a warning."""
    BUSY = auto()
    READY = auto()
    LISTENING = auto()
    PROBLEM = auto()


class Status(Protocol):
    """Where the app shows its state. Nothing here may raise."""

    def show(self, look: Look, text: str, notify: bool = False) -> None: ...

    def show_progress(self, text: str) -> None: ...

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
