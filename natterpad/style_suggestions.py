"""The writing styles that AI agents suggest. None is used until the user says yes in the window.

An agent is never told which styles there are, or that it suggested one that the user has already, as they tell whom the
user writes to. By suggesting something for the same person again within a day, it can find out what the user answered.
"""
import secrets
import time
from typing import NamedTuple

from . import styles
from .folding import fold
from .style_rules import check_style
from .suggestion_store import SuggestionStore
from .writing_style import Style


class StyleSuggestion(NamedTuple):
    id: str
    at: float
    app: str
    person: str
    ending: str
    full_stop: bool

    is_own = False  # Natterpad itself never asks for a style

    @property
    def style(self) -> Style:
        return Style(self.app, self.person, self.ending, self.full_stop)

    def is_like(self, other: "StyleSuggestion") -> bool:
        """For the same person in the same app, whatever the ending, or an agent could go on with "xxx" after "xx"."""
        return (fold(self.app), fold(self.person)) == (fold(other.app), fold(other.person))


class _StyleSuggestions(SuggestionStore[StyleSuggestion]):
    def _carry_out(self, asked: StyleSuggestion) -> str:
        styles.save(asked.style)
        return (f"Saved: your style for {asked.person} in {asked.app}. "
                "Run natterpad styles in a terminal to see if anything is missing.")

    def _is_in_use(self, asked: StyleSuggestion) -> bool:
        found = styles.find(asked.app, asked.person)
        return found is not None and found[2:] == asked.style[2:]

    def _is_allowed(self, asked: StyleSuggestion) -> bool:
        try:
            return check_style(asked.app, asked.person, asked.ending, asked.full_stop) == asked.style
        except ValueError:
            return False


STORE = _StyleSuggestions("style_suggestions.json", StyleSuggestion)


def suggest(style: Style) -> None:
    """Raises ValueError if the user can't be asked this now."""
    STORE.add(StyleSuggestion(secrets.token_hex(8), time.time(), *style))
