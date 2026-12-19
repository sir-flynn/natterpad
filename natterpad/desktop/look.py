"""How the icon near the clock shows each state."""
from enum import Enum
from typing import Protocol

from .icon import AMBER, TEAL


class Look(Enum):
    """The key's colour, the microphone's, and whether it is crossed out."""
    BUSY = ("#6b7280", "#ffffff", False)
    READY = (AMBER, TEAL, False)
    LISTENING = ("#dc2626", "#ffffff", False)
    PROBLEM = ("#ffffff", "#b91c1c", True)


class Status(Protocol):
    """Where the app shows its state. Nothing here may raise."""

    def show(self, look: Look, text: str, notify: bool = False) -> None: ...

    def show_progress(self, text: str) -> None: ...

    def finish_listening(self, text: str) -> None:
        """Leaves a problem on show until the next key press."""
