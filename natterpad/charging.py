"""Works out when the keypad's battery will be full, as the keypad itself doesn't say."""
from .battery import Battery

# Minutes that each tenth of the battery took, from empty to full.
_MINUTES = (10, 10, 10, 10, 10, 10, 10, 10, 10, 10)
_ENOUGH = 3  # percent to have seen, before this charge says more than that one


class Charge:
    """Follows one charge after another. A weaker charger soon shows in the estimate."""

    def __init__(self) -> None:
        self._last: int | None = None  # percent
        self._since: tuple[int, float] | None = None  # a moment at which the percentage went up

    def note(self, battery: Battery, now: float) -> Battery:
        """now is in seconds. Returns the battery with the minutes until it is full, if it is being charged."""
        if not battery.charging or (self._last is not None and battery.percent < self._last):
            self._last = self._since = None
        if not battery.charging:
            return battery
        if self._last is not None and battery.percent > self._last and not self._since:
            self._since = battery.percent, now
        self._last = battery.percent
        return battery._replace(minutes=round(_between(battery.percent, 100) * self._slowness(battery.percent, now)))

    def _slowness(self, percent: int, now: float) -> float:
        """2 if it takes twice as long as in _MINUTES."""
        if not self._since or percent - self._since[0] < _ENOUGH:
            return 1.0
        first, then = self._since
        return (now - then) / 60 / _between(first, percent)


def _between(first: int, last: int) -> float:
    return sum(_MINUTES[percent // 10] / 10 for percent in range(first, last))
