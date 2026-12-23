"""Remembers how high and how loud this person usually sounds, so a restart doesn't begin from nothing.

Two numbers, and never any sound or words.
"""
import json
import logging
import os
from pathlib import Path
from typing import NamedTuple

from .config import STATS_FILE

log = logging.getLogger(__name__)

VOICE_FILE = STATS_FILE.with_name("voice.json")
OTHER_VOICE_FILE = STATS_FILE.with_name("other-voice.json")  # as heard by the computer's own microphone
_MOVED = 0.5  # semitones or dB; a smaller change isn't worth saving
_HIGHEST, _QUIETEST = 36, -100  # anything beyond these is no voice


class Usual(NamedTuple):
    height: float  # of the high parts of a sentence, in semitones above 100 Hz
    loudness: float  # of its loud parts, in dB


def load(path: Path) -> Usual | None:
    """None if there is nothing usable, which only means getting to know the voice again."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        usual = Usual(float(data["height"]), float(data["loudness"]))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError) as err:
        log.warning("the usual voice could not be read: %s", type(err).__name__)
        return None
    return usual if abs(usual.height) <= _HIGHEST and _QUIETEST <= usual.loudness <= 0 else None


def save(usual: Usual, saved: Usual | None, path: Path) -> Usual | None:
    """What is saved now. A problem here must never stop dictation."""
    if saved and all(abs(new - old) < _MOVED for new, old in zip(usual, saved)):
        return saved
    temporary = path.with_suffix(".tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with temporary.open("w", encoding="utf-8") as file:
            temporary.chmod(0o600)
            json.dump({name: round(value, 1) for name, value in usual._asdict().items()}, file)
        os.replace(temporary, path)
    except OSError as err:
        log.warning("the usual voice could not be saved: %s", type(err).__name__)
        return saved
    return usual
