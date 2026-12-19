"""The `vibekey stats` command."""
import argparse
import json
from datetime import date, timedelta

from . import stats
from .config import STATS_FILE

_TYPING_WPM = 40  # a common estimate for an average typist
_WORDS_PER_PAGE = 250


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


def render(data: dict, today: date, wpm: int) -> str:
    days = data["days"]
    if not days:
        return "No stats yet. Dictate something first."
    periods = [total(days, today), total(days, today - timedelta(days=6)), total(days)]
    everything = periods[-1]
    rows = [
        ("Words spoken", lambda c: f"{c['spoken']:,}"),
        ("Words typed for you", lambda c: f"{c['typed']:,}"),
        ("Characters typed", lambda c: f"{c['characters']:,}"),
        ("Phrases", lambda c: f"{c['phrases']:,}"),
        ("Time dictating", lambda c: duration(c["seconds"])),
        ("Typing it would take", lambda c: duration(typing_seconds(c, wpm))),
        ("Time saved", lambda c: duration(typing_seconds(c, wpm) - c["seconds"])),
        ("Speaking speed", lambda c: f"{_per(c['spoken'], c['seconds'] / 60):.0f} wpm"),
    ]
    lines = [f"{'':<22}{'Today':>12}{'7 days':>12}{'All time':>12}"]
    lines += [f"{label:<22}" + "".join(f"{show(counts):>12}" for counts in periods) for label, show in rows]

    current, longest = streaks(days, today)
    best = max(days, key=lambda day: days[day].get("typed", 0))
    hour = max(range(24), key=data["hours"].__getitem__)
    corrected = _per(everything["corrected"], everything["phrases"])
    facts = [
        ("Longest phrase", f"{everything[stats.LONGEST]:,} words"),
        ("Average phrase", f"{_per(everything['typed'], everything['phrases']):.0f} words"),
        ("Fillers left out", f"{everything['fillers']:,}"),
        ("Phrases corrected", f"{everything['corrected']:,} ({corrected:.0%})"),
        ("Characters corrected", f"{everything['retyped']:,}"),
        ("Pages written", f"{everything['typed'] / _WORDS_PER_PAGE:,.1f}"),
        ("Best day", f"{best} ({days[best].get('typed', 0):,} words)"),
        ("Busiest hour", f"{hour:02}:00 to {(hour + 1) % 24:02}:00"),
        ("Days used", f"{len(days):,} since {min(days)}"),
        ("Streak", f"{_days(current)} (longest {_days(longest)})"),
    ]
    lines += ["", *(f"{label:<22}{value}" for label, value in facts)]
    lines += ["", f"Time saved assumes you type {wpm} words per minute (change it with --wpm).",
              "Time dictating is how long the mic key was held, pauses included."]
    return "\n".join(lines)


def _per(amount: float, count: float) -> float:
    return amount / count if count else 0.0


def _days(count: int) -> str:
    return f"{count:,} day" if count == 1 else f"{count:,} days"


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _confirmed() -> bool:
    try:
        return input("Delete all your stats? This can't be undone. [y/N] ").strip().lower() == "y"
    except EOFError:
        print()
        return False


def main() -> None:
    parser = argparse.ArgumentParser(prog="vibekey stats", description="Show your dictation stats.")
    parser.add_argument("--wpm", type=_positive, default=_TYPING_WPM, help="your typing speed (default: %(default)s)")
    parser.add_argument("--json", action="store_true", help="print the saved counts")
    parser.add_argument("--reset", action="store_true", help="delete every saved count")
    options = parser.parse_args()
    if options.reset:
        if _confirmed():
            stats.reset()
            print("Stats deleted.")
        return
    try:
        data = stats.load()
        print(json.dumps(data, indent=2) if options.json else render(data, date.today(), options.wpm))
    except ValueError:
        parser.exit(1, f"The stats file is damaged: {STATS_FILE}\n")


if __name__ == "__main__":
    main()
