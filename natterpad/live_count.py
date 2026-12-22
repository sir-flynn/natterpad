"""What has been said of the phrases that are not in the saved counts yet, for the open stats window.

On Linux that window is another program, so this goes through a file. Like the saved counts, it holds only numbers.
The letters are left out, as word after word they would give away how long each one is. The pace of the newest phrase
stays for a few seconds after it, so that it can be read.
"""
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

from .config import LIVE_FILE
from .pace import Pace, PaceMeter
from .settings import is_on
from .stats import COUNTS, add, phrase_counts, replace_file

log = logging.getLogger(__name__)

_READ_SECONDS = 8.0


class LiveCount:
    """Used by the thread that hears the words, and by the one that types them."""

    def __init__(self, path: Path = LIVE_FILE) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._phrases: dict[int, dict] = {}
        self._meter: PaceMeter | None = None
        self._heard: object = None  # the phrase that the meter is for
        self._pace: Pace | None = None
        self._saved: PaceMeter | None = None  # the one that this pace is from

    def clear(self) -> None:
        """What a crash may have left."""
        with self._lock:
            self._phrases.clear()
            self._forget_pace()

    def update(self, phrase: object, text: str, seconds: float, heard: float) -> None:
        """heard is when the last word ended. Saved only for another word or second, as each change is drawn."""
        counts = {**phrase_counts(text, seconds), "characters": 0}
        with self._lock:
            if phrase is not self._heard:
                self._meter, self._heard = PaceMeter(), phrase
            self._meter.note(counts["typed"], seconds, heard)
            before, pace = self._phrases.get(id(phrase)), self._meter.read()
            if not (before or counts["typed"]) or not is_on("stats"):
                return
            if not before or before["typed"] != counts["typed"] or pace != self._pace:
                self._phrases[id(phrase)], self._pace, self._saved = counts, pace, self._meter
                self._save()

    def drop(self, phrase: object) -> None:
        """It is about to be saved for good, or nothing came of it. Can be called again."""
        with self._lock:
            if self._phrases.pop(id(phrase), None):
                self._save()
                timer = threading.Timer(_READ_SECONDS, self._end, [self._saved])
                timer.daemon = True
                timer.start()

    def _end(self, meter: PaceMeter) -> None:
        with self._lock:
            if meter is self._saved:  # no words were said since
                self._forget_pace()

    def _forget_pace(self) -> None:
        self._meter = self._heard = self._pace = self._saved = None
        if self._path.exists():
            self._save()

    def _save(self) -> None:
        """A problem here must never stop dictation."""
        temporary = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            temporary.touch(mode=0o600)
            temporary.chmod(0o600)  # if it was there already
            temporary.write_text(json.dumps({"phrases": list(self._phrases.values()), "pace": self._pace}))
            replace_file(temporary, self._path)
        except OSError as err:
            log.warning("could not show the words in the stats window yet: %s", type(err).__name__)


def with_live(data: dict, now: datetime, path: Path = LIVE_FILE) -> dict:
    """Adds the phrases that are being said or typed to what load() returned, and the pace if there is one."""
    try:
        live = json.loads(path.read_text())
        for phrase in live["phrases"]:
            add({name: float(phrase[name]) if name == "seconds" else int(phrase[name]) for name in COUNTS}, data, now)
        if live["pace"]:
            words, seconds, each = live["pace"]
            data["pace"] = Pace(int(words), int(seconds), [int(count) for count in each])
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        pass  # there are none
    return data
