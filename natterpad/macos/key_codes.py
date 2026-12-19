"""What Mac key codes mean to Natterpad. Holds no macOS calls, so it can be tested anywhere."""
from ..settings import NO_KEY

CODES = {"F1": 0x7A, "F2": 0x78, "F3": 0x63, "F4": 0x76, "F5": 0x60, "F6": 0x61, "F7": 0x62, "F8": 0x64,
         "F9": 0x65, "F10": 0x6D, "F11": 0x67, "F12": 0x6F, "F13": 0x69, "F14": 0x6B, "F15": 0x71, "F16": 0x6A,
         "F17": 0x40, "F18": 0x4F, "F19": 0x50, "F20": 0x5A,
         "Insert": 0x72,  # macOS calls it Help
         NO_KEY: None}
DELETE = 0x33  # the Backspace key
RETURN = 0x24
TAB = 0x30
GRAVE = 0x32
_ARROWS = frozenset(range(0x7B, 0x7F))
_VOLUME = frozenset({0x48, 0x49, 0x4A})  # as some keyboards send them


def leaves_text_alone(code: int, command: bool, control: bool) -> bool:
    """Volume keys, and Command+Tab, Command+` and Control+arrow, which change the window or space."""
    return code in _VOLUME or (command and code in (TAB, GRAVE)) or (control and code in _ARROWS)
