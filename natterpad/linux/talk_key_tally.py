"""The rule that tells the talk key on the keyboard from everything else. No key is ever read for it.

GNOME says that something was used, but not what. The desktop's portal passes on the talk key alone: a signal for the
press, for each repeat while it is held, and for the release, with the time of the real key. So an activity without
such a signal from just before it was something else. If that can't be told, nothing is certain any more.

One thing gets past it: a click that begins and ends right at two repeats of the held key, without moving the mouse.
On a computer with far too much to do that was 5 of 100 clicks, and otherwise hardly any. Enter ends the repeats, so it
gets past only if it is also let go at the same moment as the talk key. In simulations that was about 1 in 100 of those.

activity_watch.py feeds it. All times are seconds on the clock of time.monotonic().
"""
import math
from collections import deque

# An activity follows its key within 2 ms, or 27 ms on a computer that has too much to do.
CLOSE = 0.03
_TOGETHER = 0.08  # a desktop that is held up counts two repeats of the held key as one. They come every 30 ms or so
_BLIND = 0.01  # for a moment after each activity, until it is watched again, the next one is not seen
_ROUNDING = 0.001  # the signals have whole milliseconds, rounded down


class Tally:
    def __init__(self, began: float) -> None:
        self._began = began  # when the watch was asked for
        self._placed: float | None = None  # when it was certainly there
        self._base: float | None = None  # when anything was last used before it
        self._last = 0.0  # when anything was last used since
        self._activities: deque[float] = deque()  # that are not explained yet
        self._signals: deque[float] = deque()  # that explain nothing yet
        self.broken = False  # for good

    def place(self, now: float) -> None:
        self._placed = now

    def start_from(self, activity: float) -> None:
        self._base = activity

    def activity(self, now: float) -> None:
        self._explain(now - CLOSE)
        self._last = now
        self._activities.append(now)

    def signal(self, at: float) -> None:
        """The talk key was pressed, repeated or let go at this time. The signal can arrive after its activity."""
        if at + _ROUNDING <= self._began:
            return
        if self._placed is None or at < self._placed:  # nobody can say if the watch was there in time for it
            self.broken = True
        self._signals.append(at)

    def _explain(self, until: float) -> None:
        """Every activity up to then has to have its signal by now."""
        while self._activities and self._activities[0] <= until:
            activity, own = self._activities.popleft(), []
            while self._signals and self._signals[0] <= activity:
                own.append(self._signals.popleft())
            if not own or activity - own[-1] > CLOSE + _ROUNDING or activity - own[0] > _TOGETHER:
                self.broken = True

    def last_other(self, activity: float) -> float | None:
        """When anything but the talk key was last used, or None if that isn't certain.

        activity is when the desktop says that anything at all was, in case the watch has missed something.
        """
        self._explain(math.inf)
        if self.broken or self._base is None or any(at > self._last + _BLIND for at in self._signals):
            return None
        return self._base if activity <= max(self._base, self._last) + CLOSE else None
