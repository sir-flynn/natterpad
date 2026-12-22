"""What has been said of the phrases that are not in the saved counts yet, for the open stats window.

On Linux that window is another program, so this goes through a file. Like the saved counts, it holds only numbers.
The letters are left out, as word after word they would give away how long each one is.
"""
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

from .config import LIVE_FILE
from .settings import is_on
from .stats import COUNTS, add, phrase_counts, replace_file

log = logging.getLogger(__name__)


class LiveCount:
    """Used by the thread that hears the words, and by the one that types them."""

    def __init__(self, path: Path = LIVE_FILE) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._phrases: dict[int, dict] = {}

    def clear(self) -> None:
        """What a crash may have left."""
        with self._lock:
            self._phrases.clear()
            if self._path.exists():
                self._save()

    def update(self, phrase: object, text: str, seconds: float) -> None:
        """Saved only when there is another word, as each change is drawn."""
        counts = {**phrase_counts(text, seconds), "characters": 0}
        with self._lock:
            if self._phrases.get(id(phrase), {"typed": 0})["typed"] != counts["typed"] and is_on("stats"):
                self._phrases[id(phrase)] = counts
                self._save()

    def drop(self, phrase: object) -> None:
        """It is about to be saved for good, or nothing came of it. Can be called again."""
        with self._lock:
            if self._phrases.pop(id(phrase), None):
                self._save()

    def _save(self) -> None:
        """A problem here must never stop dictation."""
        temporary = self._path.with_suffix(".tmp")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            temporary.touch(mode=0o600)
            temporary.chmod(0o600)  # if it was there already
            temporary.write_text(json.dumps(list(self._phrases.values())))
            replace_file(temporary, self._path)
        except OSError as err:
            log.warning("could not show the words in the stats window yet: %s", type(err).__name__)


def with_live(data: dict, now: datetime, path: Path = LIVE_FILE) -> dict:
    """Adds the phrases that are being said or typed to what load() returned."""
    try:
        phrases = json.loads(path.read_text())
        for phrase in phrases:
            add({name: float(phrase[name]) if name == "seconds" else int(phrase[name]) for name in COUNTS}, data, now)
    except (OSError, ValueError, TypeError, KeyError):
        pass  # there are none
    return data
