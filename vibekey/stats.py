"""Lifetime usage counts. Only numbers are ever saved, never anything that was said."""
import json
import logging
import os
from datetime import datetime
from pathlib import Path

from .config import STATS_ENABLED, STATS_FILE

log = logging.getLogger(__name__)

# What is counted for each day. The longest phrase is a maximum and the rest are sums.
COUNTS = ("phrases", "spoken", "typed", "characters", "seconds", "fillers", "corrected", "retyped")
LONGEST = "longest"


def empty() -> dict:
    return {"days": {}, "hours": [0] * 24}


def load(path: Path = STATS_FILE) -> dict:
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        return empty()


def record_phrase(screen: str, seconds: float, spoken: int, fillers: int, retyped: int,
                  path: Path = STATS_FILE, now: datetime | None = None) -> None:
    """Add one finished phrase to today's counts. A problem here must never stop dictation."""
    words = len(screen.split())
    if not STATS_ENABLED or not words:
        return
    now = now or datetime.now()
    phrase = {
        "phrases": 1, "spoken": max(spoken, words), "typed": words, "characters": len(screen.strip()),
        "seconds": seconds, "fillers": fillers, "corrected": int(retyped > 0), "retyped": retyped,
    }
    try:
        data = _load_or_set_aside(path)
        day = data["days"].setdefault(now.date().isoformat(), {})
        for name in COUNTS:
            day[name] = round(day.get(name, 0) + phrase[name], 1)
        day[LONGEST] = max(day.get(LONGEST, 0), words)
        data["hours"][now.hour] += words
        _save(data, path)
    except Exception as err:
        log.warning("could not save the usage counts: %s", type(err).__name__)


def _load_or_set_aside(path: Path) -> dict:
    """A damaged file is renamed, not overwritten, so its counts can still be rescued."""
    try:
        data = load(path)
        if isinstance(data["days"], dict) and len(data["hours"]) == 24:
            return data
    except (ValueError, KeyError, TypeError):
        pass
    log.warning("the usage counts were unreadable; starting again and keeping the old file")
    path.replace(path.with_suffix(".damaged"))
    return empty()


def _save(data: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data))
    temporary.chmod(0o600)
    os.replace(temporary, path)
