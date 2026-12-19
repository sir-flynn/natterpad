"""Draws the stats screen. Uses only block characters that every console font has."""
from datetime import date, timedelta

from . import stats
from .summary import count_days, duration, per, streaks, total, typing_seconds
from .terminal import Pen

_WIDTH = 66
_BAR = 44
_CHART_ROWS = 3
_WORDS_PER_PAGE = 250
_HALF = _WIDTH // 2


def render(data: dict, today: date, colour: bool = False) -> str:
    days, wpm = data["days"], data["wpm"]
    if not days:
        return "No stats yet. Dictate something first."
    pen = Pen(colour)
    everything = total(days)
    sections = [
        _headline(pen, everything, wpm),
        _totals(pen, days, today, wpm),
        _speed(pen, everything, wpm),
        _week(pen, days, today),
        _hours(pen, data["hours"]),
        _details(pen, data, everything, today),
        [pen.quiet(f"Time saved assumes you type {wpm} words a minute. Change it with --wpm."),
         pen.quiet("Dictating time is how long the mic key was held, pauses included.")],
    ]
    return "\n".join(["", *("\n".join([*(f"  {line}".rstrip() for line in section), ""]) for section in sections)])


def _heading(pen: Pen, text: str, width: int = _WIDTH) -> str:
    return pen.heading(text) + " " + pen.quiet("─" * (width - len(text) - 1))


def _headline(pen: Pen, counts: dict, wpm: int) -> list[str]:
    saved = typing_seconds(counts, wpm) - counts["seconds"]
    first = f"{duration(saved)} saved" if saved > 0 else "No time saved yet"
    rest = f"  ·  {counts['typed']:,} words  ·  {counts['typed'] / _WORDS_PER_PAGE:,.1f} pages"
    return [pen.bar("█ ") + pen.strong(first) + rest]


def _totals(pen: Pen, days: dict, today: date, wpm: int) -> list[str]:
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
    lines = [_heading(pen, "Totals"), pen.quiet(f"{'':<24}{'Today':>14}{'7 days':>14}{'All time':>14}")]
    for label, show in rows:
        today_value, week, always = (f"{show(counts):>14}" for counts in periods)
        lines.append(f"{label:<24}{today_value}{week}{pen.strong(always)}")
    return lines


def _speed(pen: Pen, counts: dict, wpm: int) -> list[str]:
    speaking = per(counts["spoken"], counts["seconds"] / 60)
    return [_heading(pen, "Speed"), *_bars(pen, [("Speaking", speaking), ("Typing", wpm)], " wpm")]


def _week(pen: Pen, days: dict, today: date) -> list[str]:
    week = [today - timedelta(days=ago) for ago in range(6, -1, -1)]
    counts = [(f"{day:%a} {day.day:>2}", days.get(day.isoformat(), {}).get("typed", 0)) for day in week]
    return [_heading(pen, "Words in the last 7 days"), *_bars(pen, counts)]


def _bars(pen: Pen, rows: list[tuple[str, float]], unit: str = "") -> list[str]:
    most = max(value for _, value in rows)
    lines = []
    for label, value in rows:
        bar = "▄" * _level(value, most, _BAR)  # half height, so the rows stay apart
        lines.append(f"{label:<10}{pen.bar(bar)} {pen.strong(f'{value:,.0f}{unit}')}")
    return lines


def _hours(pen: Pen, hours: list[int]) -> list[str]:
    """A column for each hour, two characters wide."""
    levels = [_level(count, max(hours), _CHART_ROWS * 2) for count in hours]
    lines = [_heading(pen, "Words by hour of the day")]
    for row in range(_CHART_ROWS - 1, -1, -1):
        columns = ("█" if level >= row * 2 + 2 else "▄" if level == row * 2 + 1 else " " for level in levels)
        lines.append(pen.bar(" ".join(columns).rstrip()))
    lines.append(pen.quiet("".join(f"{hour:02}".ljust(6) for hour in range(0, 24, 3)).rstrip()))
    return lines


def _details(pen: Pen, data: dict, counts: dict, today: date) -> list[str]:
    """Two lists side by side."""
    days, hours = data["days"], data["hours"]
    current, longest = streaks(days, today)
    best = max(days, key=lambda day: days[day].get("typed", 0))
    hour = hours.index(max(hours))
    phrases = [
        ("Longest", f"{counts[stats.LONGEST]:,} words"),
        ("Average", f"{per(counts['typed'], counts['phrases']):.0f} words"),
        ("Corrected", f"{counts['corrected']:,} ({per(counts['corrected'], counts['phrases']):.0%})"),
        ("Letters fixed", f"{counts['retyped']:,}"),
        ("Fillers cut", f"{counts['fillers']:,}"),
    ]
    habits = [
        ("Streak", count_days(current)),
        ("Best streak", count_days(longest)),
        ("Best day", _short(best)),
        ("Busiest hour", f"{hour:02}:00 to {(hour + 1) % 24:02}:00"),
        ("Days used", f"{len(days):,} since {_short(min(days))}"),
    ]
    lines = [f"{_heading(pen, 'Phrases', _HALF - 2)}  {_heading(pen, 'Habits', _HALF)}"]
    for (left, value), (right, other) in zip(phrases, habits, strict=True):
        lines.append(f"{left:<14}{pen.strong(f'{value:<{_HALF - 14}}')}{right:<13}{pen.strong(other)}")
    return lines


def _level(value: float, most: float, steps: int) -> int:
    """How many of `steps` to draw. Anything above zero gets at least one."""
    return max(1, round(value / most * steps)) if value > 0 else 0


def _short(day: str) -> str:
    when = date.fromisoformat(day)
    return f"{when.day} {when:%b %Y}"
