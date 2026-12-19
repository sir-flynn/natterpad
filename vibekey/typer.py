"""Types text into the focused window through a virtual keyboard (GB layout)."""
import logging
import threading
import time

from evdev import UInput
from evdev import ecodes as e

from .focus import focused_app_name, modifier_for_app

log = logging.getLogger(__name__)

_NORMALISE = str.maketrans({
    "‘": "'", "’": "'", "“": '"', "”": '"',
    "–": "-", "—": "-", "…": "...", "\n": " ", "\t": " ",
})

_PLAIN = {
    " ": e.KEY_SPACE, "-": e.KEY_MINUS, "=": e.KEY_EQUAL, "[": e.KEY_LEFTBRACE,
    "]": e.KEY_RIGHTBRACE, ";": e.KEY_SEMICOLON, "'": e.KEY_APOSTROPHE, "#": e.KEY_BACKSLASH,
    "`": e.KEY_GRAVE, ",": e.KEY_COMMA, ".": e.KEY_DOT, "/": e.KEY_SLASH, "\\": e.KEY_102ND,
}
_SHIFTED = {
    "!": e.KEY_1, '"': e.KEY_2, "£": e.KEY_3, "$": e.KEY_4, "%": e.KEY_5, "^": e.KEY_6,
    "&": e.KEY_7, "*": e.KEY_8, "(": e.KEY_9, ")": e.KEY_0, "_": e.KEY_MINUS, "+": e.KEY_EQUAL,
    "{": e.KEY_LEFTBRACE, "}": e.KEY_RIGHTBRACE, ":": e.KEY_SEMICOLON, "@": e.KEY_APOSTROPHE,
    "~": e.KEY_BACKSLASH, "¬": e.KEY_GRAVE, "<": e.KEY_COMMA, ">": e.KEY_DOT, "?": e.KEY_SLASH,
    "|": e.KEY_102ND,
}
_KEY_DELAY = 0.008


def typeable(text: str) -> str:
    """The characters that will actually be sent, in order."""
    return "".join(char for char in text.translate(_NORMALISE) if _keystroke(char))


def _keystroke(char: str) -> tuple[int, bool] | None:
    if char.isascii() and char.isalpha():
        return getattr(e, f"KEY_{char.upper()}"), char.isupper()
    if char.isascii() and char.isdigit():
        return getattr(e, f"KEY_{char}"), False
    if char in _PLAIN:
        return _PLAIN[char], False
    if char in _SHIFTED:
        return _SHIFTED[char], True
    return None


class Typer:
    def __init__(self) -> None:
        keys = {code for code, _ in filter(None, map(_keystroke, map(chr, range(32, 127))))}
        keys |= set(_SHIFTED.values()) | {
            e.KEY_LEFTSHIFT, e.KEY_LEFTCTRL, e.KEY_LEFTALT, e.KEY_BACKSPACE,
        }
        self._ui = UInput({e.EV_KEY: sorted(keys)}, name="vibekey-dictation")
        self._lock = threading.Lock()

    def type(self, text: str) -> int:
        """Type text. Returns how many keystrokes were actually sent."""
        count = 0
        with self._lock:
            for char in text.translate(_NORMALISE):
                stroke = _keystroke(char)
                if stroke:
                    self._tap(*stroke)
                    count += 1
                else:
                    log.debug("no GB keystroke for %r; skipped", char)
        return count

    def backspace(self, count: int) -> None:
        with self._lock:
            for _ in range(count):
                self._tap(e.KEY_BACKSPACE, False)

    def delete_word(self) -> None:
        """Delete the word before the cursor, as the focused app defines a word."""
        modifier = e.KEY_LEFTALT if modifier_for_app(focused_app_name()) == "alt" else e.KEY_LEFTCTRL
        with self._lock:
            self._chord(modifier, e.KEY_BACKSPACE)

    def _chord(self, modifier: int, key: int) -> None:
        self._emit(modifier, 1)
        try:
            self._emit(key, 1)
            self._emit(key, 0)
        finally:
            self._emit(modifier, 0)

    def _tap(self, code: int, shift: bool) -> None:
        if shift:
            self._emit(e.KEY_LEFTSHIFT, 1)
        self._emit(code, 1)
        self._emit(code, 0)
        if shift:
            self._emit(e.KEY_LEFTSHIFT, 0)

    def _emit(self, code: int, value: int) -> None:
        self._ui.write(e.EV_KEY, code, value)
        self._ui.syn()
        time.sleep(_KEY_DELAY)

