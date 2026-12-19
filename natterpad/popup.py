"""What the pop-up shows. Each platform draws it in its own way."""
from collections.abc import Iterable, Sequence
from typing import NamedTuple, Protocol

from .battery import Battery
from .changes import Run

_LONGEST = 320  # characters; the newest words of a longer phrase are shown
_MOST_CARDS = 4
FINAL_SECONDS = 1.5
NOTICE_SECONDS = 10.0

Card = tuple[Run, ...]  # one phrase in pieces, each marked as corrected or not; empty means listening


class View(NamedTuple):
    """The phrases on show, oldest first. Each newer one is drawn above the last."""
    cards: tuple[Card, ...]
    listening: bool = False  # the newest one is still being spoken
    seconds: float = 0.0  # hidden again after this long, or kept if 0


class Popup(Protocol):
    """A window that never takes the focus. Nothing here may raise, as dictation must go on."""

    battery: Battery | None  # the keypad's, drawn under the microphone once it is known

    def show(self, view: View) -> None: ...

    def hide(self) -> None: ...


def card(runs: Iterable[Run]) -> Card:
    """Keep the end of the text, starting at a whole word."""
    kept: list[Run] = []
    room = _LONGEST
    for text, marked in reversed(list(runs)):
        if len(text) > room:
            kept.append((text[len(text) - room:].partition(" ")[2], marked))
            kept.append(("… ", False))
            break
        kept.append((text, marked))
        room -= len(text)
    return tuple(run for run in reversed(kept) if run[0])


def plain(text: str) -> Card:
    return card([(text, False)] if text else [])


def stack(cards: Sequence[Card], listening: bool) -> View:
    """The phrase being typed and the newest ones, so that a long queue still fits on the screen."""
    return View((*cards[:1], *cards[1:][1 - _MOST_CARDS:]), listening)


def notice(text: str) -> View:
    return View((plain(text),), seconds=NOTICE_SECONDS)
