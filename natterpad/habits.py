"""Notices what somebody often says twice, to ask them once whether that is meant.

The counts are only in memory. A stutter sounds the same, so nothing is kept without a yes, and small words, which
people stutter most, are never asked about.
"""
import logging
from collections import OrderedDict

from .cleanup import ANSWERS, GREETINGS, SENTENCE_MARKS, Word, is_filler, keeps_repeat, split_mark
from .folding import plain_word
from .names import find, load
from .settings import is_on
from .suggestions import suggest

log = logging.getLogger(__name__)

_OFTEN = 3  # phrases with the same repeat
_MOST = 100  # repeats that are counted at a time
_SMALL = frozenset(
    "a about after all also am an and any are as at be because been before being but by can could did do does doing "
    "done each for from get go going got has have having he her here him his how i if in into is it its just like "
    "may maybe me might mine more most must my not now of off on or our ours out over said say shall she should so "
    "some than that the their them then there these they thing think this those through to too under until up us "
    "was we well were what when where which while who whose why will with would you your yours".split())


def said_twice(words: list[Word]) -> frozenset[str]:
    """What a phrase says twice in a row and could be meant, as it would stand in the list of names."""
    said = [(plain_word(body), mark) for body, mark in (split_mark(text.strip()) for _, _, text in words)
            if body and not is_filler(body)]
    return frozenset(saying for number, ((one, mark), (two, _)) in enumerate(zip(said, said[1:]))
                     if one == two and (saying := _saying(one, number == 0, mark in SENTENCE_MARKS)))


def _saying(word: str, opens: bool, ended: bool) -> str:
    """ended is for two sentences, as in "It is in production. Production is down"."""
    if word in GREETINGS:  # both words stay for everybody, but not everybody would put a mark there
        return f"{word.capitalize()} {word}!" if opens else ""
    if ended or len(word) < 3 or not word.isalpha() or word in _SMALL | ANSWERS or keeps_repeat(word):
        return ""
    return f"{word.capitalize()} {word}"


class Habits:
    def __init__(self) -> None:
        self._counts: OrderedDict[str, int] = OrderedDict()  # the one heard longest ago comes first

    def notice(self, sayings: frozenset[str]) -> None:
        """Ask about what has now been said often enough. The question waits in Natterpad's window."""
        if not is_on("learn"):
            self._counts.clear()
            return
        for saying in sayings:
            self._counts[saying] = self._counts.pop(saying, 0) + 1
            if self._counts[saying] >= _OFTEN:
                del self._counts[saying]
                _ask(saying)
        while len(self._counts) > _MOST:
            self._counts.popitem(last=False)


def _ask(saying: str) -> None:
    if find(load(), saying):
        return
    try:
        suggest(saying)
    except ValueError:
        log.info("something is often said twice, but the user has said no to it, or has enough questions")
    except OSError as err:
        log.warning("a question about something that is often said twice could not be saved: %s", type(err).__name__)
