"""Tells the user that there is a question about their names, styles or repeats. The window never opens by itself, as a
key press or a click that was meant for something else could then land in it.
"""
import logging
import threading
import time
from collections.abc import Callable

from .old_suggestions import delete_old
from .open_questions import waiting
from .style_suggestions import StyleSuggestion

log = logging.getLogger(__name__)

_EVERY = 1.0
_WHERE = "Nothing changes unless you say yes: choose Answer a question in the toad's menu, or in the settings."
_NEWS = f"An AI agent suggests a change to your names. {_WHERE}"
_STYLE_NEWS = f"An AI agent suggests how to end your messages to somebody. {_WHERE}"
_MIXED_NEWS = f"There are questions for you, about names and about how you end your messages. {_WHERE}"
_OWN_NEWS = f"There is something that you often say twice in a row. Should Natterpad keep it? {_WHERE}"


class SuggestionMonitor:
    def __init__(self, wait_until_idle: Callable[[], None], show_count: Callable[[int], None],
                 tell: Callable[[str], None]) -> None:
        self._wait_until_idle = wait_until_idle
        self._show_count = show_count
        self._tell = tell
        self._told: set[str] = set()
        self._count = 0
        self._can_delete = True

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
        self._delete_old()
        numbers = {suggestion.id for suggestion in waiting()}
        if len(numbers) != self._count:
            self._count = len(numbers)
            self._show_count(self._count)
        if numbers - self._told:
            self._wait_until_idle()
            news = [one for one in waiting() if one.id not in self._told]  # the user may have answered meanwhile
            self._told |= {one.id for one in news}
            if news:
                about_styles = [isinstance(one, StyleSuggestion) for one in news]
                self._tell(_OWN_NEWS if all(one.is_own for one in news) else _STYLE_NEWS if all(about_styles)
                           else _MIXED_NEWS if any(about_styles) else _NEWS)

    def _delete_old(self) -> None:
        """What can't be deleted now is tried again each time, but logged once."""
        try:
            delete_old()
            self._can_delete = True
        except OSError as err:
            if self._can_delete:
                log.warning("old suggestions could not be deleted: %s", type(err).__name__)
            self._can_delete = False
