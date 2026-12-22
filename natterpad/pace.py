"""How fast somebody is talking right now, against their own keyboard.

Only the number of words in each whole second is kept, as the exact time of every word would hint at which it was.
"""
from typing import NamedTuple

from .config import COMMIT_LAG
from .summary import per

SHOWN = 30  # seconds in the graph
_WINDOW = 5  # seconds that each pace is the average of
_ENOUGH = 2  # seconds before there is a pace
_USUAL = 0.05  # this near to the usual pace is the usual pace


class Pace(NamedTuple):
    words: int
    seconds: int
    each: list[int]  # the words in each of the last seconds

    def columns(self) -> list[int]:
        """Words a minute, second by second."""
        windows = [self.each[max(0, end - _WINDOW):end] for end in range(1, len(self.each) + 1)]
        return [round(sum(window) / max(_ENOUGH, len(window)) * 60) for window in windows][-SHOWN:]


class PaceMeter:
    """For one phrase."""

    def __init__(self) -> None:
        self._each = [0]  # the last second is not over yet
        self._words = 0
        self._heard = 0.0

    def note(self, words: int, seconds: float, heard: float) -> None:
        """There are so many words now, the last of which ended at heard. Later words are not known at once."""
        until = int(max(heard, seconds - COMMIT_LAG))
        self._each += [0] * (until + 1 - len(self._each))
        new = max(0, words - self._words)  # fewer if one was cancelled
        for number in range(1, new + 1):  # several can arrive together
            self._each[int(self._heard + (heard - self._heard) * number / new)] += 1
        self._words, self._heard = words, heard

    def read(self) -> Pace | None:
        over = self._each[:-1]
        return Pace(sum(over), len(over), over[-(SHOWN + _WINDOW - 1):]) if len(over) >= _ENOUGH else None


def against_keyboard(pace: Pace, wpm: int) -> str:
    behind = round(pace.words - wpm * pace.seconds / 60)
    if behind < 1:
        return "Your keyboard would be keeping up"
    return f"Your keyboard would be {behind:,} {'word' if behind == 1 else 'words'} behind"


def against_usual(pace: Pace, counts: dict) -> str:
    """counts are those of all time."""
    now, usual = pace.columns()[-1], per(counts["spoken"], counts["seconds"] / 60)
    if not now:
        return "A pause to think"
    change = now / usual - 1 if usual else 0
    if abs(change) < _USUAL:
        return f"Your usual pace is {usual:,.0f} wpm"
    return f"{abs(change):.0%} {'faster' if change > 0 else 'slower'} than your usual {usual:,.0f} wpm"
