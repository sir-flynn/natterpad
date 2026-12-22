"""Measures how somebody's thoughts flow: how much they hesitate, and how varied their words are.

Only sums are saved. To compare the newest words with each other, they are kept in memory as numbers, until nobody has
talked for a minute. Those are made with a key that is new each time, so they mean nothing anywhere else.
"""
import re
import secrets
import threading
from collections import deque
from hashlib import blake2b
from typing import NamedTuple

SPAN = 50  # words that are compared with each other, as longer texts always repeat more
_QUIET = 60.0  # seconds until the words are forgotten
_HESITATION = 0.3  # seconds of silence between two words; less is just how somebody speaks
_SENTENCE_ENDS = (".", "?", "!")
# The words that were timed, the seconds that they took, the silence between them, and how many different words there
# were in each span, with the number of spans.
MEASURES = ("said", "talked", "silent", "spans", "different")


class Timing(NamedTuple):
    """Of one phrase, from its first word to its last."""
    said: int = 0
    talked: float = 0.0  # without the silences
    silent: float = 0.0  # inside sentences


def time_words(words: list[tuple[float, float, str]]) -> Timing:
    """Each word is its start, its end and its text. A silence after a sentence is no hesitation, but isn't talk."""
    if not words:
        return Timing()
    silent = between = 0.0
    for (_, end, word), (start, _, _) in zip(words, words[1:]):
        if start - end < _HESITATION:
            continue
        if word.rstrip().endswith(_SENTENCE_ENDS):
            between += start - end
        else:
            silent += start - end
    return Timing(len(words), max(0.0, words[-1][1] - words[0][0] - silent - between), silent)


class Thinking:
    """begin() and end() are called around every phrase, and measure() once its words are typed, which can be later."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recent: deque[bytes] = deque(maxlen=SPAN)
        self._timer: threading.Timer | None = None  # there is none while somebody talks
        self.forget()

    def begin(self) -> None:
        with self._lock:
            self._stop_timer()

    def end(self) -> None:
        with self._lock:
            self._start_timer()

    def measure(self, text: str, timing: Timing) -> dict[str, float]:
        """What a phrase adds to MEASURES."""
        spans = different = 0
        with self._lock:
            for word in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold()):
                self._recent.append(blake2b(word.encode(), key=self._key, digest_size=8).digest())
                if len(self._recent) == SPAN:
                    spans += 1
                    different += len(set(self._recent))
            if self._timer:
                self._start_timer()
        return {"said": timing.said, "talked": timing.talked, "silent": timing.silent, "spans": spans,
                "different": different}

    def forget(self) -> None:
        with self._lock:
            self._recent.clear()
            self._key = secrets.token_bytes(16)

    def _start_timer(self) -> None:
        self._stop_timer()
        self._timer = threading.Timer(_QUIET, self.forget)
        self._timer.daemon = True
        self._timer.start()

    def _stop_timer(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
