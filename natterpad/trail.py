"""What Natterpad typed last and where the cursor is in it, to know how the next phrase fits in."""
import re
from collections.abc import Callable
from enum import Enum, auto
from typing import NamedTuple

from .cleanup import drop_last_word

SOONEST = 0.04  # seconds; the user may press Enter this soon after an ending, so a later key is not our own
_KEPT, _KEPT_AFTER = 400, 200  # characters in all, and how many of them after the cursor; only in memory
_ENDINGS = (".", "?", "!", ":", "…")
_CLOSERS = "\"')]”’"
_FIRST_WORD = re.compile(r"A\b|[A-Z][a-z]+")
_LAST_WORD = re.compile(r"\w+\W*$")  # most apps stop within "don't" and "half-way" too
_NEXT_WORD = re.compile(r"\W*\w+|\W+$")
_CLINGING = ".,;:!?…)]”’"  # no space comes before these
_LEADING = re.compile(r"""[([{£$€/“‘-]$|(?:^|\s)["']$""")  # or after these
_ABBREVIATION = re.compile(r"\.[A-Za-z]\.$")  # such as p.m.


class Move(Enum):
    """What the keypad's own keys do to the cursor or the text before it."""
    LEFT = auto()  # to the start of a word
    RIGHT = auto()  # to the end of one
    LETTER = auto()  # by one letter, to either side
    BACKSPACE = auto()


class Ending(NamedTuple):
    """How the last phrase ends in the window, and how it would have without the user's writing style."""
    typed: str
    plain: str


class Trail:
    """Only worth anything while the cursor is still where it was left, which the caller has to know."""

    def __init__(self) -> None:
        self.forget()

    def forget(self) -> None:
        self.window: str | None = None
        self.at = 0.0  # when the last key was sent
        self._text = ""  # before the cursor
        self._after = ""  # and after it
        self._joined = False  # the end of a sentence before the cursor was deleted
        self._ending: Ending | None = None
        self.astray = False  # our own keys moved the cursor to where there may be words after it

    def stray(self, window: str | None, now: float) -> None:
        """Nothing is known any more but that, until the user does something else."""
        self.forget()
        self.window, self.at, self.astray = window, now, True

    def add(self, window: str | None, text: str, now: float) -> None:
        if window != self.window:
            self.forget()
        self.window, self.at = window, now
        self._after = self._after[:_KEPT_AFTER]
        self._text = (self._text + text)[len(self._after) - _KEPT:]
        self._joined = False
        self._ending = None

    def end_with(self, ending: Ending) -> None:
        """What was just added ends like this."""
        self._ending = ending

    @property
    def ending(self) -> Ending | None:
        """None if there is nothing to take back, or if the cursor isn't right after it."""
        found = self._ending
        return found if found and not self._after and self._text.endswith(found.typed) else None

    def take_back(self, ending: Ending, now: float) -> None:
        self._text = self._text[:len(self._text) - len(ending.typed)] + ending.plain
        self._ending, self.at = None, now

    def holds(self, window: str | None, activity: float | None, own_keys: float) -> bool:
        """True if nothing can have moved the cursor from where our typing left it in this window.

        own_keys is how long our own typing can take to count as activity. After an ending it is less, as the user
        may press Enter very soon, and deleting anything after that would be wrong.
        """
        if self._ending:
            own_keys = min(own_keys, SOONEST)
        return bool(window) and window == self.window and activity is not None and activity <= self.at + own_keys

    def drop_word(self, now: float) -> None:
        if self._text.rstrip(" ").endswith("\n"):
            return self.forget()  # apps differ in what they delete there
        kept, dropped = drop_last_word(self._text)
        self._shorten_ending(len(dropped))
        self._text = kept
        self._note_dropped(dropped)
        self.at = now

    def follow(self, move: Move, now: float) -> None:
        """Keep up with the cursor, or forget everything where that can't be done."""
        self.at = now
        if move is Move.LEFT and (word := _LAST_WORD.search(self._text)) and "\n" not in word.group():
            self._text = self._text[:word.start()]
            self._after = word.group() + self._after
            self._joined = False
        elif move is Move.RIGHT and (word := _NEXT_WORD.match(self._after)) and "\n" not in word.group():
            self._text += word.group()
            self._after = self._after[word.end():]
            self._joined = False
        elif move is Move.BACKSPACE and self._text:
            self._shorten_ending(1)
            self._note_dropped(self._text[-1])
            self._text = self._text[:-1]
        elif move is not Move.BACKSPACE or not self.astray:  # which deleting changes nothing about
            self.forget()

    def _shorten_ending(self, count: int) -> None:
        """Characters are about to go. A full stop that was left out is still owed until a word itself goes."""
        ending, self._ending = self.ending, None
        if ending is None:
            return
        if count > len(ending.typed):
            self._note_dropped(ending.plain)
        elif ending.plain or count < len(ending.typed):
            self._ending = ending._replace(typed=ending.typed[:len(ending.typed) - count])

    def _note_dropped(self, text: str) -> None:
        self._joined = self._joined or text.rstrip().rstrip(_CLOSERS).endswith(_ENDINGS)

    @property
    def empty(self) -> bool:
        """True if nothing is known to be before the cursor."""
        return not self._text.strip()

    @property
    def in_the_middle(self) -> bool:
        """True if there are words after the cursor."""
        return bool(self._after.strip())

    @property
    def needs_space(self) -> bool:
        """True right after a word."""
        return bool(self._text) and not self._text[-1].isspace() and not _LEADING.search(self._text)

    @property
    def has_space(self) -> bool:
        """True if what comes after the cursor needs no space before it."""
        return self._after[:1].isspace() or self._after[:1] in tuple(_CLINGING)

    @property
    def goes_on(self) -> bool:
        """True if the words after the cursor are the rest of a sentence, so nothing before them should end it."""
        following = self._after.lstrip()
        if self._text.strip() and not self.unfinished and not self._text.rstrip().endswith(":"):
            return False  # a new sentence may start with a small letter too, as scOS does
        return bool(following) and (following[0].islower() or following[0] in _CLINGING
                                    or (self.unfinished and not self._joined))

    @property
    def unfinished(self) -> bool:
        """True in the middle of a sentence. False too when nothing is left to judge by."""
        if self._text.endswith("\n"):
            return False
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


def without_stop(text: str) -> str:
    """The text without a full stop at its end. Other marks mean something, so they stay."""
    words = text.rstrip()
    kept = words.endswith("..") or _ABBREVIATION.search(words)
    return words[:-1] + text[len(words):] if words.endswith(".") and not kept else text
