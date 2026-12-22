"""Measures how somebody's thoughts flow: the pauses between their phrases, and how varied their words are.

Only sums are saved. To compare the newest words with each other, they are kept in memory as numbers, until nobody has
talked for a minute. Those are made with a key that is new each time, so they mean nothing anywhere else.
"""
import re
import secrets
import threading
from collections import deque
from hashlib import blake2b

SPAN = 50  # words that are compared with each other, as longer texts always repeat more
LONGEST_PAUSE = 60.0  # seconds; after that, it was a break and not a thought
MEASURES = ("gaps", "gap_seconds", "spans", "different")  # different is the sum of the different words in each span


class Thinking:
    """begin() and end() are called around every phrase, and measure() once its words are typed, which can be later."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recent: deque[bytes] = deque(maxlen=SPAN)
        self._key = b""
        self._ended_at: float | None = None
        self._timer: threading.Timer | None = None  # there is none while somebody talks
        self._clear()

    def begin(self, now: float) -> float | None:
        """The seconds since the last phrase, or None if that was a break."""
        with self._lock:
            self._stop_timer()
            pause = None if self._ended_at is None else now - self._ended_at
            if pause is not None and 0 <= pause <= LONGEST_PAUSE:
                return pause
            self._clear()
            return None

    def end(self, now: float) -> None:
        with self._lock:
            self._ended_at = now
            self._start_timer()

    def measure(self, text: str, pause: float | None) -> dict[str, float]:
        """What a phrase that came after this pause adds to MEASURES."""
        spans = different = 0
        with self._lock:
            for word in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold()):
                self._recent.append(blake2b(word.encode(), key=self._key, digest_size=8).digest())
                if len(self._recent) == SPAN:
                    spans += 1
                    different += len(set(self._recent))
            if self._timer:
                self._start_timer()
        return {"gaps": int(pause is not None), "gap_seconds": round(pause or 0, 1), "spans": spans,
                "different": different}

    def forget(self) -> None:
        with self._lock:
            self._clear()

    def _clear(self) -> None:
        self._recent.clear()
        self._key = secrets.token_bytes(16)
        self._ended_at = None

    def _start_timer(self) -> None:
        self._stop_timer()
        self._timer = threading.Timer(LONGEST_PAUSE, self.forget)
        self._timer.daemon = True
        self._timer.start()

    def _stop_timer(self) -> None:
        if self._timer:
            self._timer.cancel()
            self._timer = None
