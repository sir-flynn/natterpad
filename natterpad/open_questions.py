"""All that waits for a yes or no in Natterpad's window, about names and about writing styles."""
from collections.abc import Callable

from . import style_suggestions, suggestions
from .style_suggestions import StyleSuggestion
from .suggestion_store import SuggestionStore
from .suggestions import Suggestion

STORES = (suggestions.STORE, style_suggestions.STORE)


def waiting() -> list[Suggestion | StyleSuggestion]:
    """The oldest first, so that another question never takes the place of the one that the user is reading."""
    return sorted((asked for store in STORES for asked in store.waiting()), key=lambda asked: asked.at)


def last_answer() -> str:
    return next(filter(None, (store.last_answer() for store in STORES)), "")


def answer(number: str, yes: bool) -> None:
    """Does nothing if this question is no longer open. Raises ValueError or OSError if a yes can't be carried out."""
    for_each(lambda store: store.answer(number, yes))


def go_on() -> None:
    """The user has seen what the last answer did."""
    for_each(lambda store: store.go_on())


def for_each(do: Callable[[SuggestionStore], None]) -> None:
    """A file that can't be used now doesn't keep the other one from its turn. Its OSError is raised afterwards."""
    problem = None
    for store in STORES:
        try:
            do(store)
        except OSError as err:
            problem = err
    if problem:
        raise problem
