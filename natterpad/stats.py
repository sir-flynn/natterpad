"""Lifetime usage counts. Only numbers are ever saved, never anything that was said."""
import json
import logging
import os
import time
from datetime import date, datetime
from pathlib import Path

from filelock import FileLock

from .config import LIVE_FILE, STATS_FILE
from .settings import is_on

log = logging.getLogger(__name__)

# What is counted for each day. The longest phrase is a maximum and the rest are sums.
COUNTS = ("phrases", "spoken", "typed", "characters", "seconds", "fillers", "corrected", "retyped")
LONGEST = "longest"
AVERAGE_WPM = 40  # a common estimate for an average typist
FEELINGS = ("Foggy", "Normal", "Sharp")  # what somebody can say about their mind today, saved as 1 to 3
_LOCK_SECONDS = 1.0
_REPLACE_TRIES = 20


def empty() -> dict:
    return {"days": {}, "hours": [0] * 24, "wpm": AVERAGE_WPM}


def load(path: Path = STATS_FILE) -> dict:
    """The saved counts. Raises ValueError if the file is damaged."""
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return empty()
    if not _valid(data):
        raise ValueError("not a stats file")
    return data


def remember_wpm(wpm: int, path: Path = STATS_FILE) -> None:
    """Save the user's typing speed, which time saved is worked out from."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with _lock(path):
        _save({**load(path), "wpm": wpm}, path)


def remember_feeling(feeling: int, path: Path = STATS_FILE, today: date | None = None) -> None:
    """How the user says that their mind is today, or 0 to take that back."""
    if feeling and not _is_feeling(feeling):
        raise ValueError(f"no such feeling: {feeling}")
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with _lock(path):
        data = load(path)
        feelings = data.setdefault("feelings", {})
        feelings[(today or date.today()).isoformat()] = feeling
        data["feelings"] = {day: felt for day, felt in feelings.items() if felt}
        _save(data, path)


def reset(path: Path = STATS_FILE) -> None:
    """Delete the counts, and any copies left by a crash or a damaged file."""
    if not path.parent.exists():
        return
    with _lock(path):
        for item in [*path.parent.glob(f"{path.stem}*"), *path.parent.glob(f"{LIVE_FILE.stem}.*")]:
            if item.suffix != ".lock":
                item.unlink(missing_ok=True)


def record_phrase(screen: str, seconds: float, spoken: int, fillers: int, retyped: int,
                  thinking: dict[str, float] | None = None, path: Path = STATS_FILE,
                  now: datetime | None = None) -> None:
    """Add one finished phrase to today's counts. A problem here must never stop dictation.

    thinking is what it adds to the measures in thinking.py, if the user wants those.
    """
    if not screen.split() or not is_on("stats"):
        return
    now = now or datetime.now()
    phrase = phrase_counts(screen, seconds, spoken, fillers, retyped)
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with _lock(path):
            data = _load_or_set_aside(path, now)
            add(phrase, data, now)
            day = data["days"][now.date().isoformat()]
            for name, amount in (thinking or {}).items():
                day[name] = round(day.get(name, 0) + amount, 2)
            _save(data, path)
    except Exception as err:
        log.warning("could not save the usage counts: %s", type(err).__name__)


def phrase_counts(screen: str, seconds: float, spoken: int = 0, fillers: int = 0, retyped: int = 0) -> dict:
    words = len(screen.split())
    return {"phrases": 1, "spoken": max(spoken, words), "typed": words, "characters": len(screen.strip()),
            "seconds": seconds, "fillers": fillers, "corrected": int(retyped > 0), "retyped": retyped}


def add(phrase: dict, data: dict, now: datetime) -> None:
    """To the counts of that day and hour."""
    day = data["days"].setdefault(now.date().isoformat(), {})
    for name in COUNTS:
        day[name] = round(day.get(name, 0) + phrase[name], 1)
    day[LONGEST] = max(day.get(LONGEST, 0), phrase["typed"])
    data["hours"][now.hour] += phrase["typed"]


def _lock(path: Path) -> FileLock:
    """Keeps the service and `natterpad stats --reset` from undoing each other."""
    return FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS)


def _is_feeling(felt: object) -> bool:
    return type(felt) is int and 1 <= felt <= len(FEELINGS)


def _valid(data: object) -> bool:
    if not isinstance(data, dict):
        return False
    days, hours = data.get("days"), data.get("hours")
    if not isinstance(days, dict) or not isinstance(hours, list) or len(hours) != 24:
        return False
    if not all(isinstance(counts, dict) for counts in days.values()):
        return False
    feelings = data.get("feelings", {})
    if not isinstance(feelings, dict) or not all(map(_is_feeling, feelings.values())):
        return False
    try:
        for day in days:
            date.fromisoformat(day)
    except ValueError:
        return False
    if data.setdefault("wpm", AVERAGE_WPM) == 0:
        return False
    numbers = [data["wpm"], *hours, *(count for counts in days.values() for count in counts.values())]
    return all(type(number) in {int, float} and number >= 0 for number in numbers)


def _load_or_set_aside(path: Path, now: datetime) -> dict:
    """A damaged file is renamed, not overwritten, so its counts can still be rescued."""
    try:
        return load(path)
    except ValueError:
        log.warning("the usage counts were unreadable; starting again and keeping the old file")
        path.replace(path.with_name(f"{path.stem}-damaged-{now:%Y%m%d-%H%M%S}.json"))
        return empty()


def _save(data: dict, path: Path) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as file:
        temporary.chmod(0o600)
        json.dump(data, file)
        file.flush()
        os.fsync(file.fileno())  # a power cut must not leave an empty file
    replace_file(temporary, path)


def replace_file(temporary: Path, path: Path) -> None:
    """Windows refuses this while another program, or our own stats window, looks at the file. That is soon over."""
    for _ in range(_REPLACE_TRIES - 1):
        try:
            os.replace(temporary, path)
            return
        except PermissionError:
            time.sleep(0.01)
    os.replace(temporary, path)
