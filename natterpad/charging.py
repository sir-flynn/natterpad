"""Works out when the keypad's battery will be full, as the keypad itself doesn't say."""
from .battery import Battery

# Minutes that each tenth of the battery took, from empty to full, on a real keypad. The first two are a guess, as that
# charge had begun before it was timed.
_MINUTES = (24, 24, 24, 24, 24, 24, 24, 24, 24, 6)
_STEP = 10  # percent, the steps that the keypad reports its level in
_FASTEST, _SLOWEST = 0.5, 3.0  # times those minutes; anything else is a mistake


class Charge:
    """Follows one charge after another. A weaker charger soon shows in the estimate.

    The level says something only at the moment that it goes up. From then on, the time is counted down.
    """

    def __init__(self) -> None:
        self._forget()

    def _forget(self) -> None:
        self._percent: int | None = None
        self._first_rise: tuple[int, float] | None = None  # the level it went up to, and when
        self._slowness = 1.0  # 2 if it takes twice as long as in _MINUTES
        self._full_at = 0.0

    def note(self, battery: Battery, now: float) -> Battery:
        """Returns the battery with the minutes until it is full, if it is being charged.

        now is in seconds, on a clock that goes on while the computer sleeps.
        """
        percent = battery.percent
        if not battery.charging or (self._percent is not None and percent < self._percent):
            self._forget()
        if not battery.charging:
            return battery
        if percent != self._percent:
            if self._first_rise:
                level, then = self._first_rise
                self._slowness = min(max((now - then) / 60 / _between(level, percent), _FASTEST), _SLOWEST)
            elif self._percent is not None:
                self._first_rise = percent, now
            self._percent = percent
            self._full_at = now + 60 * self._slowness * _between(percent, 100)
        least = self._slowness * _between(min(percent + _STEP, 100), 100)  # it hasn't got to the next step yet
        return battery._replace(minutes=round(max((self._full_at - now) / 60, least, percent < 100)))


def _between(first: int, last: int) -> float:
    return sum(_MINUTES[percent // 10] / 10 for percent in range(first, last))
