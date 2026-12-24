"""Tells the user that an AI agent has a question about a name. The window never opens by itself, as a key press or a
click that was meant for something else could then land in it.
"""
import logging
import threading
import time
from collections.abc import Callable

from .suggestions import waiting

log = logging.getLogger(__name__)

_EVERY = 1.0
_NEWS = ("An AI agent suggests a change to your names. Nothing changes unless you say yes: choose Check a name in the "
         "toad's menu, or in the settings.")


class SuggestionMonitor:
    def __init__(self, wait_until_idle: Callable[[], None], show_count: Callable[[int], None],
                 tell: Callable[[str], None]) -> None:
        self._wait_until_idle = wait_until_idle
        self._show_count = show_count
        self._tell = tell
        self._told: set[str] = set()
        self._count = 0

    def start(self) -> None:
        threading.Thread(target=self._run, name="suggestions", daemon=True).start()

    def _run(self) -> None:
        while True:
            try:
                self.look()
            except Exception as err:
                log.warning("the suggestions could not be looked at: %s", type(err).__name__)
            time.sleep(_EVERY)

    def look(self) -> None:
        numbers = {suggestion.id for suggestion in waiting()}
        if len(numbers) != self._count:
            self._count = len(numbers)
            self._show_count(self._count)
        if numbers - self._told:
            self._wait_until_idle()
            news = {suggestion.id for suggestion in waiting()} - self._told  # the user may have answered meanwhile
            self._told |= news
            if news:
                self._tell(_NEWS)
