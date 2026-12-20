"""What Natterpad typed last, to know whether the next phrase carries on the same sentence."""
import re
from collections.abc import Callable

from .cleanup import drop_last_word

_KEPT = 60  # characters; only in memory, and only the end matters
_ENDINGS = (".", "?", "!", ":", "…")
_CLOSERS = "\"')]”’"
_FIRST_WORD = re.compile(r"A\b|[A-Z][a-z]+")


class Trail:
    """Only worth anything while the cursor is still where it was left, which the caller has to know."""

    def __init__(self) -> None:
        self.forget()

    def forget(self) -> None:
        self.window: str | None = None
        self.at = 0.0  # when the last key was sent
        self._text = ""

    def add(self, window: str | None, text: str, now: float) -> None:
        kept = self._text if window == self.window else ""
        self.window, self.at, self._text = window, now, (kept + text)[-_KEPT:]

    def holds(self, window: str | None, activity: float | None, own_keys: float) -> bool:
        """True if nothing can have moved the cursor from where our typing left it in this window.

        own_keys is how long our own typing can take to count as activity.
        """
        return bool(window) and window == self.window and activity is not None and activity <= self.at + own_keys

    def drop_word(self, now: float) -> None:
        self._text, _ = drop_last_word(self._text)
        self.at = now

    @property
    def unfinished(self) -> bool:
        """True in the middle of a sentence. False too when nothing is left to judge by."""
        text = self._text.rstrip().rstrip(_CLOSERS)
        return bool(text) and not text.endswith(_ENDINGS)


def opening(text: str, names: tuple[str, ...], token_id: Callable[[str], int | None]) -> str:
    """The first word as it is written in the middle of a sentence, or "" if it is the same there.

    The speech model's own words tell names from others. They are numbered by how common they are,
    so " keyboard" comes before " Keyboard", but " London" before " london", if that is there at all.
    """
    match = _FIRST_WORD.match(text)
    if match is None or text[match.end():match.end() + 1].isalnum():
        return ""
    word = match.group()
    if any(re.match(rf"{re.escape(name)}(?!\w)", text, re.IGNORECASE) for name in names):
        return ""
    small, capital = token_id("Ġ" + word.lower()), token_id("Ġ" + word)  # Ġ is how it writes a space
    return word.lower() if small is not None and (capital is None or small < capital) else ""


def reopen(text: str, start: str) -> str:
    """The text with this first word instead, if it is the same one."""
    end = len(start)
    return start + text[end:] if text[:end].lower() == start and not text[end:end + 1].isalnum() else text
