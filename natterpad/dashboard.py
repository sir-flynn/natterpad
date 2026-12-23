"""Draws the stats screen. Uses only block characters that every console font has."""
from datetime import date

from . import facts
from .summary import total
from .terminal import Pen

_WIDTH = 66
_BAR = 44
_CHART_ROWS = 3
_HALF = _WIDTH // 2


def render(data: dict, today: date, colour: bool = False) -> str:
    days, wpm = data["days"], data["wpm"]
    if not days:
        return "No stats yet. Dictate something first."
    pen = Pen(colour)
    everything = total(days)
    sections = [
        _headline(pen, everything, wpm),
        _totals(pen, facts.totals(days, today, wpm)),
        [_heading(pen, "Speed"), *_bars(pen, facts.speeds(everything, wpm), " wpm")],
        [_heading(pen, "Words in the last 7 days"),
         *_bars(pen, [(f"{day:%a} {day.day:>2}", words) for day, words in facts.week(days, today)])],
        _hours(pen, data["hours"]),
        _details(pen, facts.phrases(everything), facts.habits(data, today)),
        [pen.quiet(f"Time saved assumes you type {wpm} words a minute. Change it with --wpm."),
         pen.quiet("Dictating time is how long the talk key was held, pauses included.")],
    ]
    return "\n".join(["", *("\n".join([*(f"  {line}".rstrip() for line in section), ""]) for section in sections)])


def _heading(pen: Pen, text: str, width: int = _WIDTH) -> str:
    return pen.mark(text) + " " + pen.quiet("─" * (width - len(text) - 1))


def _headline(pen: Pen, counts: dict, wpm: int) -> list[str]:
    saved, rest = facts.headline(counts, wpm)
    return [pen.bar("█ ") + pen.strong(saved) + f"  ·  {rest}"]


def _totals(pen: Pen, rows: list[facts.Totals]) -> list[str]:
    lines = [_heading(pen, "Totals"), pen.quiet(f"{'':<24}{'Today':>14}{'7 days':>14}{'All time':>14}")]
    lines += [f"{label:<24}{today:>14}{week:>14}{pen.strong(f'{always:>14}')}" for label, today, week, always in rows]
    return lines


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


def _details(pen: Pen, phrases: list[facts.Fact], habits: list[facts.Fact]) -> list[str]:
    """Two lists side by side."""
    lines = [f"{_heading(pen, 'Phrases', _HALF - 2)}  {_heading(pen, 'Habits', _HALF)}"]
    for (left, value), (right, other) in zip(phrases, habits, strict=True):
        lines.append(f"{left:<14}{pen.strong(f'{value:<{_HALF - 14}}')}{right:<13}{pen.strong(other)}")
    return lines


def _level(value: float, most: float, steps: int) -> int:
    """How many of `steps` to draw. Anything above zero gets at least one."""
    return max(1, round(value / most * steps)) if value > 0 else 0
