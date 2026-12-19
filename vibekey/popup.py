"""What the pop-up shows. Each platform draws it in its own way."""
from collections.abc import Iterable
from typing import NamedTuple, Protocol

from .changes import Run

_LONGEST = 320  # characters; the newest words of a longer phrase are shown
FINAL_SECONDS = 1.5
NOTICE_SECONDS = 10.0


class View(NamedTuple):
    """Pieces of text, each marked as corrected or not. An empty one means listening."""
    runs: tuple[Run, ...]
    seconds: float = 0.0  # hidden again after this long, or kept if 0


class Popup(Protocol):
    """A window that never takes the focus. Nothing here may raise, as dictation must go on."""

    def show(self, view: View) -> None: ...

    def hide(self) -> None: ...


def view(runs: Iterable[Run], seconds: float = 0.0) -> View:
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
    return View(tuple(run for run in reversed(kept) if run[0]), seconds)


def plain(text: str, seconds: float = 0.0) -> View:
    return view([(text, False)] if text else [], seconds)
