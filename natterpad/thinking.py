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
    """Phrases are measured by the thread that types them, and forgotten by a timer."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recent: deque[bytes] = deque(maxlen=SPAN)
        self._key = b""
        self._released_at: float | None = None
        self._timer: threading.Timer | None = None

    def measure(self, text: str, pressed_at: float, released_at: float) -> dict[str, float]:
        """What the next phrase adds to MEASURES. Without words, it only ends the pause."""
        with self._lock:
            pause = pressed_at - self._released_at if self._released_at is not None else -1.0
            thought = 0 <= pause <= LONGEST_PAUSE
            if not thought:
                self._clear()
            self._released_at = released_at
            self._forget_later()
            spans = different = 0
            for word in re.findall(r"[^\W_]+(?:['’][^\W_]+)*", text.casefold()):
                self._recent.append(blake2b(word.encode(), key=self._key, digest_size=8).digest())
                if len(self._recent) == SPAN:
                    spans += 1
                    different += len(set(self._recent))
        return {"gaps": int(thought), "gap_seconds": round(pause, 1) if thought else 0, "spans": spans,
                "different": different}

    def forget(self) -> None:
        with self._lock:
            self._clear()

    def _clear(self) -> None:
        self._recent.clear()
        self._key = secrets.token_bytes(16)
        self._released_at = None

    def _forget_later(self) -> None:
        if self._timer:
            self._timer.cancel()
        self._timer = threading.Timer(LONGEST_PAUSE, self.forget)
        self._timer.daemon = True
        self._timer.start()
