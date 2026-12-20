"""A small celebration when today's words reach a round number."""
import logging
import threading
import time
from collections.abc import Callable
from datetime import date

from .popup import Popup, celebration
from .stats import load

log = logging.getLogger(__name__)

_FIRST = (1000, 2500, 5000)
_THEN_EVERY = 5000
_SETTLE = 2.0  # after a phrase, so that a quick second one is left in peace


def reached(before: int, now: int) -> int | None:
    """The highest milestone that was passed between these two counts."""
    top = next((words for words in reversed(_FIRST) if words <= now), 0)
    top = max(top, now // _THEN_EVERY * _THEN_EVERY)
    return top if top > before else None


def words_today() -> int:
    return load()["days"].get(date.today().isoformat(), {}).get("typed", 0)


class Milestones:
    """Looks at the saved counts after each phrase. Nothing is counted while stats are off."""

    def __init__(self, busy: Callable[[], bool], popup: Popup) -> None:
        """busy also covers a notice that must not be replaced."""
        self._busy = busy
        self._popup = popup
        self._phrase_done = threading.Event()
        self._seen: tuple[date, int] | None = None

    def start(self) -> None:
        threading.Thread(target=self._run, name="milestones", daemon=True).start()

    def phrase_done(self) -> None:
        self._phrase_done.set()

    def _run(self) -> None:
        while True:
            try:
                self.check()
            except Exception as err:
                log.warning("today's words could not be read: %s", type(err).__name__)
            self._phrase_done.wait()
            time.sleep(_SETTLE)
            while self._busy():  # in the pop-up, a phrase is only counted once it has been typed
                time.sleep(_SETTLE)
            self._phrase_done.clear()

    def check(self) -> None:
        """The first look only notes where today stands, so that a restart celebrates nothing twice."""
        today, words = date.today(), words_today()
        if self._seen is None:
            self._seen = today, words
            return
        day, before = self._seen
        milestone = reached(before if day == today else 0, words)
        if milestone and self._busy():
            return  # the next phrase will do
        self._seen = today, words
        if milestone:
            self._popup.show(celebration(f"{milestone:,} words today. Nicely said!"))
