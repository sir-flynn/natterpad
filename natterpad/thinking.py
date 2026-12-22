"""Measures how somebody's thoughts flow: the gaps between their phrases, and how varied their words are.

Only sums are saved. To compare the newest words with each other, they are kept in memory for a while as numbers that
Python makes up afresh each time it starts, never as words.
"""
import re
from collections import deque

SPAN = 50  # words that are compared with each other, as longer texts always repeat more
_LONGEST_GAP = 60.0  # seconds; after that, it was a break and not a thought
MEASURES = ("gaps", "gap_seconds", "spans", "different")  # different is the sum of the different words in each span


class Thinking:
    def __init__(self) -> None:
        self._recent: deque[int] = deque(maxlen=SPAN)
        self._released_at: float | None = None

    def measure(self, text: str, pressed_at: float, released_at: float) -> dict[str, float]:
        """What the next phrase adds to MEASURES."""
        gap = pressed_at - self._released_at if self._released_at is not None else _LONGEST_GAP + 1
        self._released_at = released_at
        thought = 0 <= gap <= _LONGEST_GAP
        if not thought:
            self._recent.clear()
        spans = different = 0
        for word in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold()):
            self._recent.append(hash(word))
            if len(self._recent) == SPAN:
                spans += 1
                different += len(set(self._recent))
        return {"gaps": int(thought), "gap_seconds": round(gap, 1) if thought else 0, "spans": spans,
                "different": different}

    def forget(self) -> None:
        self._recent.clear()
        self._released_at = None
