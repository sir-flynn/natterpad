"""How somebody's thoughts flow today, next to their own usual day. It compares, and never diagnoses."""
from datetime import date, timedelta
from math import isfinite
from statistics import mean, pstdev
from typing import NamedTuple

from .summary import per
from .thinking import SPAN

NEEDED = 3  # days before there is anything usual
_PHRASES = 10  # on a day, for it to say something
_WINDOW = 28  # days that make up what is usual
_LEAST_SPREAD = 0.15  # of the usual, so that very even days don't make a small change look large
_MOST = 2.0  # spreads from the usual
_POINTS = 20  # for each spread


class Measure(NamedTuple):
    name: str
    unit: str
    more_is_flow: bool
    least: float = 0.0  # the smallest spread that counts as one, in its own unit


PACE, FLOW, HESITATION, VARIETY = MEASURES = (
    Measure("Pace", "{:.0f} words a minute", True), Measure("Flow", "{:.0f} words in one go", True),
    Measure("Few pauses", "{:.0f}% silence in sentences", False, 3.0),  # a few seconds more in a day say little
    Measure("Variety", f"{{:.0f}} of {SPAN} words differ", True))


class Day(NamedTuple):
    when: date
    phrases: int
    values: dict[Measure, float]  # those that were measured
    feeling: int = 0  # as in stats.FEELINGS, from 1, if they told


class Reading(NamedTuple):
    """One day, next to the others."""
    day: Day
    usual: dict[Measure, float]
    lean: dict[Measure, float]  # how far towards flow each is from the usual, from -_MOST to _MOST
    score: int  # 50 on a usual day


def measured_days(data: dict, today: date, window: int = _WINDOW) -> list[Day]:
    """Those of the last window days on which enough was said, oldest first."""
    first = (today - timedelta(days=window - 1)).isoformat()
    feelings = data.get("feelings", {})
    return [_day(date.fromisoformat(name), counts, feelings.get(name, 0))
            for name, counts in sorted(data["days"].items())
            if first <= name <= today.isoformat() and counts.get("phrases", 0) >= _PHRASES]


def _day(when: date, counts: dict, feeling: int) -> Day:
    def of(name: str) -> float:
        return counts.get(name, 0)
    shares = {FLOW: (of("typed"), of("phrases")), VARIETY: (of("different"), of("spans"))}
    if of("said") >= of("typed") / 2:  # else too little of the day was timed, as when this was turned on at its end
        shares |= {PACE: (60 * of("said"), of("talked")),
                   HESITATION: (100 * of("silent"), of("silent") + of("talked"))}
    values = {measure: per(*share) for measure, share in shares.items() if share[1]}
    if not all(map(isfinite, values.values())):
        raise ValueError("impossible figures")
    return Day(when, of("phrases"), values, feeling)


def read(days: list[Day]) -> list[Reading]:
    """Each day next to all of the others. Empty until there are enough of them."""
    return [_read(day, [other for other in days if other is not day]) for day in days] if len(days) >= NEEDED else []


def _read(day: Day, others: list[Day]) -> Reading:
    usual, lean = {}, {}
    for measure, value in day.values.items():
        known = [other.values[measure] for other in others if measure in other.values]
        if len(known) < NEEDED - 1:
            continue
        usual[measure] = mean(known)
        spread = max(pstdev(known), _LEAST_SPREAD * usual[measure], measure.least) or 1.0
        away = (value - usual[measure]) / spread
        lean[measure] = max(-_MOST, min(_MOST, away if measure.more_is_flow else -away))
    return Reading(day, usual, lean, round(50 + _POINTS * (mean(lean.values()) if lean else 0)))
