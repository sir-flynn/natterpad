"""Works out totals, streaks and time saved from the saved counts."""
from datetime import date, timedelta

from . import stats


def total(days: dict[str, dict], since: date | None = None) -> dict:
    """Add up the days from `since` onwards, or all of them."""
    chosen = [counts for day, counts in days.items() if since is None or day >= since.isoformat()]
    summed = {name: sum(counts.get(name, 0) for counts in chosen) for name in stats.COUNTS}
    summed[stats.LONGEST] = max((counts.get(stats.LONGEST, 0) for counts in chosen), default=0)
    return summed


def streaks(days: dict[str, dict], today: date) -> tuple[int, int]:
    """Days in a row with dictation: the current run, and the longest ever."""
    used = {date.fromisoformat(day) for day in days}
    longest = run = 0
    previous = None
    for day in sorted(used):
        run = run + 1 if previous and day - previous == timedelta(days=1) else 1
        longest = max(longest, run)
        previous = day
    current = run if previous and today - previous <= timedelta(days=1) else 0
    return current, longest


def typing_seconds(counts: dict, wpm: int) -> float:
    """How long the same text takes to type. Typing speed counts five characters as a word."""
    return counts["characters"] / 5 / wpm * 60


def duration(seconds: float) -> str:
    sign = "-" if seconds < 0 else ""
    minutes, rest = divmod(round(abs(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{sign}{hours:,}h {minutes:02}m"
    return f"{sign}{minutes}m {rest:02}s"


def per(amount: float, count: float) -> float:
    return amount / count if count else 0.0


def count_days(count: int) -> str:
    return f"{count:,} day" if count == 1 else f"{count:,} days"
