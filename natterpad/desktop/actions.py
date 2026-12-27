"""What the watched keys ask for."""
from enum import Enum, auto


class Action(Enum):
    PRESS = auto()
    STILL_HELD = auto()  # an auto-repeat of the talk key
    RELEASE = auto()
    KEYBOARD_PRESS = auto()  # the same three for the key that uses the computer's own microphone
    KEYBOARD_STILL_HELD = auto()
    KEYBOARD_RELEASE = auto()
    KEYBOARD_OFF = auto()  # that key was turned off in the settings during a phrase
    CANCEL = auto()
    CONFIRM = auto()  # Enter, kept from the window
    LOOK = auto()  # for the microphones that are connected now
    OTHER = auto()
