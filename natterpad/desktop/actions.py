"""What the watched keys ask for."""
from enum import Enum, auto


class Action(Enum):
    PRESS = auto()
    STILL_HELD = auto()  # an auto-repeat of the talk key
    RELEASE = auto()
    CANCEL = auto()
    CONFIRM = auto()  # Enter, kept from the window
    OTHER = auto()
