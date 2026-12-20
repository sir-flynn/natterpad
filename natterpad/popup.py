"""What the pop-up shows. Each platform draws it in its own way."""
import re
from collections.abc import Iterable, Sequence
from typing import NamedTuple, Protocol

import numpy as np

from .battery import Battery
from .changes import Run

_LONGEST = 320  # characters; the newest words of a longer phrase are shown
_MOST_CARDS = 4
_TRAIL = (0.6, 0.3)  # how much of the words typed last still shows, the newest first
NOTICE_SECONDS = 10.0
_CELEBRATION_SECONDS = 4.0
LOUDEST = 5
_QUIETEST_DB, _LOUDEST_DB = -55.0, -20.0


class Piece(NamedTuple):
    text: str
    corrected: bool = False
    shown: float = 1.0  # 0 once it has faded away, though it keeps its place


Card = tuple[Piece, ...]  # one phrase; empty means listening


class View(NamedTuple):
    """The phrases on show, oldest first. Each newer one is drawn above the last.

    The panels are see-through unless the user is speaking.
    """
    cards: tuple[Card, ...]
    listening: bool = False  # the newest one is still being spoken
    seconds: float = 0.0  # hidden again after this long, or kept if 0
    hop: bool = False  # jump for joy, like a toad


class Popup(Protocol):
    """A window that never takes the focus. Nothing here may raise, as dictation must go on."""

    battery: Battery | None  # the keypad's, drawn under the microphone once it is known

    def show(self, view: View) -> None: ...

    def hide(self) -> None: ...

    def hear(self, level: int) -> None:
        """How loud the voice is now, from 0 to LOUDEST."""


def loudness(samples: np.ndarray) -> int:
    """From 0 to LOUDEST. Even a whisper shows."""
    if not len(samples):
        return 0
    decibels = 20 * np.log10(np.sqrt(np.mean(samples ** 2)) + 1e-6)
    return round(LOUDEST * float(np.clip((decibels - _QUIETEST_DB) / (_LOUDEST_DB - _QUIETEST_DB), 0, 1)))


def card(runs: Iterable[Run]) -> Card:
    """Keep the end of the text, starting at a whole word."""
    kept: list[Piece] = []
    room = _LONGEST
    for text, marked in reversed(list(runs)):
        if len(text) > room:
            kept.append(Piece(text[len(text) - room:].partition(" ")[2], marked))
            kept.append(Piece("… "))
            break
        kept.append(Piece(text, marked))
        room -= len(text)
    return tuple(piece for piece in reversed(kept) if piece.text)


def plain(text: str) -> Card:
    return card([(text, False)] if text else [])


def fade(phrase: Card, left: int) -> Card:
    """Let the words go as they are typed. This many words, at the end, are still to come."""
    words = [(text, piece.corrected) for piece in phrase for text in re.findall(r"\s+|\S+", piece.text)]
    trail = [0.0, *reversed(_TRAIL)]
    faded: list[Piece] = []
    for text, corrected in reversed(words):
        if left > 0:
            faded.append(Piece(text, corrected))
            left -= bool(text.strip())
        else:
            faded.append(Piece(text, corrected, trail[-1]))
            if text.strip() and len(trail) > 1:
                trail.pop()
    return tuple(reversed(faded))


def stack(cards: Sequence[Card], listening: bool) -> View:
    """The phrase being typed and the newest ones, so that a long queue still fits on the screen."""
    return View((*cards[:1], *cards[1:][1 - _MOST_CARDS:]), listening)


def notice(text: str) -> View:
    return View((plain(text),), seconds=NOTICE_SECONDS)


def celebration(text: str) -> View:
    return View((plain(text),), seconds=_CELEBRATION_SECONDS, hop=True)
