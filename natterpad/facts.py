"""The figures on the stats screen, ready to show. The terminal and the stats window share them."""
from datetime import date, timedelta
from typing import NamedTuple

from . import stats
from .summary import count_days, duration, per, streaks, total, typing_seconds

_WORDS_PER_PAGE = 250

Fact = tuple[str, str]
Detail = tuple[str, list[Fact]]  # a title and what is under it


class Totals(NamedTuple):
    label: str
    today: str
    week: str
    always: str


def headline(counts: dict, wpm: int) -> tuple[str, str]:
    """The time saved, then the words and pages."""
    saved = typing_seconds(counts, wpm) - counts["seconds"]
    return (f"{duration(saved)} saved" if saved > 0 else "No time saved yet",
            f"{counts['typed']:,} words  ·  {counts['typed'] / _WORDS_PER_PAGE:,.1f} pages")


def totals(days: dict, today: date, wpm: int) -> list[Totals]:
    periods = [total(days, today), total(days, today - timedelta(days=6)), total(days)]
    rows = [
        ("Time saved", lambda c: duration(typing_seconds(c, wpm) - c["seconds"])),
        ("Time dictating", lambda c: duration(c["seconds"])),
        ("Typing it would take", lambda c: duration(typing_seconds(c, wpm))),
        ("Words spoken", lambda c: f"{c['spoken']:,}"),
        ("Words typed for you", lambda c: f"{c['typed']:,}"),
        ("Characters typed", lambda c: f"{c['characters']:,}"),
        ("Phrases", lambda c: f"{c['phrases']:,}"),
    ]
    return [Totals(label, *(show(counts) for counts in periods)) for label, show in rows]


def speeds(counts: dict, wpm: int) -> list[tuple[str, float]]:
    return [("Speaking", per(counts["spoken"], counts["seconds"] / 60)), ("Typing", wpm)]


def week(days: dict, today: date) -> list[tuple[date, int]]:
    """The words typed on each of the last seven days."""
    dates = [today - timedelta(days=ago) for ago in range(6, -1, -1)]
    return [(day, days.get(day.isoformat(), {}).get("typed", 0)) for day in dates]


def speed_details(counts: dict, wpm: int) -> list[Detail]:
    """In the order of speeds."""
    return [
        ("Speaking", [("Words spoken", f"{counts['spoken']:,}"), ("Time dictating", duration(counts["seconds"]))]),
        ("Typing", [("Your typing speed", f"{wpm} wpm"),
                    ("The same text takes", duration(typing_seconds(counts, wpm)))]),
    ]


def day_details(days: dict, day: date, wpm: int) -> Detail:
    counts = total({day.isoformat(): days.get(day.isoformat(), {})})
    return f"{day:%A} {day.day} {day:%B}", [
        ("Words", f"{counts['typed']:,}"),
        ("Phrases", f"{counts['phrases']:,}"),
        ("Time dictating", duration(counts["seconds"])),
        ("Time saved", duration(typing_seconds(counts, wpm) - counts["seconds"])),
        ("Speaking speed", f"{per(counts['spoken'], counts['seconds'] / 60):,.0f} wpm"),
    ]


def hour_details(hours: list[int], hour: int) -> Detail:
    return _hour(hour), [("Words", f"{hours[hour]:,}"), ("Share of all words", f"{per(hours[hour], sum(hours)):.0%}")]


def phrases(counts: dict) -> list[Fact]:
    return [
        ("Longest", f"{counts[stats.LONGEST]:,} words"),
        ("Average", f"{per(counts['typed'], counts['phrases']):.0f} words"),
        ("Corrected", f"{counts['corrected']:,} ({per(counts['corrected'], counts['phrases']):.0%})"),
        ("Letters fixed", f"{counts['retyped']:,}"),
        ("Fillers cut", f"{counts['fillers']:,}"),
    ]


def habits(data: dict, today: date) -> list[Fact]:
    days, hours = data["days"], data["hours"]
    current, longest = streaks(days, today)
    best = max(days, key=lambda day: days[day].get("typed", 0))
    hour = hours.index(max(hours))
    return [
        ("Streak", count_days(current)),
        ("Best streak", count_days(longest)),
        ("Best day", _short(best)),
        ("Busiest hour", _hour(hour)),
        ("Days used", f"{len(days):,} since {_short(min(days))}"),
    ]


def _hour(hour: int) -> str:
    return f"{hour:02}:00 to {(hour + 1) % 24:02}:00"


def _short(day: str) -> str:
    when = date.fromisoformat(day)
    return f"{when.day} {when:%b %Y}"
