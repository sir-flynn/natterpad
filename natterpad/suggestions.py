"""What AI agents ask to change in the list of names, and what Natterpad asks about words that are often said twice.
Nothing of it is used until the user says yes in the window.
"""
import secrets
import time
from typing import NamedTuple

from . import names
from .folding import fold
from .name_rules import check_heard, check_name
from .sayings import is_twice
from .spelling import every_spelling
from .suggestion_store import SuggestionStore, can_be_shown

_LONGEST_SAYING = 60  # characters


class Suggestion(NamedTuple):
    """Without heard, it is only about how the name is written."""
    id: str
    at: float
    forget: bool
    name: str
    heard: str

    @property
    def is_own(self) -> bool:
        """Asked by Natterpad itself, as agents can't suggest a word that is said twice."""
        return not self.forget and not self.heard and is_twice(self.name)

    def is_like(self, other: "Suggestion") -> bool:
        """Whether it would change the same words to the same letters, whatever the capitals and signs.

        Never between an agent's and Natterpad's own, as the answer would tell the agent what the user says.
        """
        if self.is_own != other.is_own:
            return False
        one, two = (set(map(fold, every_spelling(suggestion.heard))) for suggestion in (self, other))
        return self.forget == other.forget and fold(self.name) == fold(other.name) and not one.isdisjoint(two)


class _NameSuggestions(SuggestionStore[Suggestion]):
    def _carry_out(self, asked: Suggestion) -> str:
        if asked.forget:
            names.remove(asked.name)
            return f"{asked.name} is no longer corrected."
        names.add(asked.name, [asked.heard] if asked.heard else [])
        if asked.is_own:
            return f"From your next phrase, “{asked.name}” is typed when you say it."
        if asked.heard:
            return f"From your next phrase, “{asked.heard}” is typed as {asked.name}."
        return f"From your next phrase, the name is written as {asked.name}."

    def _is_in_use(self, asked: Suggestion) -> bool:
        try:
            if asked.forget:
                return names.find(names.read(), asked.name) is None
            before, after = names.plan(asked.name, [asked.heard] if asked.heard else [])
            return before == after
        except (OSError, ValueError):
            return False

    def _is_allowed(self, asked: Suggestion) -> bool:
        """Names that the user has listed don't have to follow the rules for agents, such as C#."""
        if not asked.name or not can_be_shown(asked.name) or not can_be_shown(asked.heard):
            return False
        if asked.forget:
            return True
        if asked.is_own:
            return len(asked.name) <= _LONGEST_SAYING
        try:
            return ((asked.name in names.load_names() or check_name(asked.name) == asked.name)
                    and (not asked.heard or check_heard(asked.heard) == asked.heard))
        except ValueError:
            return False


STORE = _NameSuggestions("suggestions.json", Suggestion)


def suggest(name: str, heard: str = "", forget: bool = False) -> None:
    """Raises ValueError if the user can't be asked this now."""
    STORE.add(Suggestion(secrets.token_hex(8), time.time(), forget, name, heard))


def waiting() -> list[Suggestion]:
    """The oldest first."""
    return STORE.waiting()
