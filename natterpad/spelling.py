"""Writes words the British or the American way. The speech model mixes the two."""
import re
from functools import lru_cache

from . import spellings
from .names import load_names
from .settings import get

_WORD = re.compile(r"\S+")
_LETTERS = re.compile(r"[A-Za-z]+")
_NO_PROSE = re.compile(r"[@/\\_\d]|\.\w")  # an address, a file or a piece of code
_NEW_VERB = re.compile(r"(\w{2,}[^\Ws])iz(e[ds]?|ing|ers?|ations?)")  # "tokenize", but not "resize"
_NUMBER = re.compile(r"[\d.,]*\d|one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|eleven|twelve|\w+ty|"
                     r"hundred|thousand|million|few|square|cubic", re.IGNORECASE)
_LENGTH = {"meter": "metre", "meters": "metres"}  # otherwise, it could be a parking meter
_MOSTLY = {"tires": "tyres"}  # rarely what somebody does


@lru_cache(maxsize=1)
def _pairs(language: str) -> dict[str, str]:
    british = language == "english"
    lines = (spellings.TO_BRITISH if british else spellings.TO_AMERICAN).split("\n")
    return dict(line.split() for line in lines if line) | (_MOSTLY if british else {})


def respell(text: str) -> str:
    """The text in the spelling of the language setting.

    A word with a capital in the middle of a sentence is a name, such as the World Health Organization, so it stays.
    """
    language = get("language")
    pairs = _pairs(language)
    names = {word.lower() for name in load_names() for word in _LETTERS.findall(name)}
    before = "."

    def change(match: re.Match[str]) -> str:
        nonlocal before
        word, last = match.group(), before
        before = word
        if _NO_PROSE.search(word):
            return word
        first = last.rstrip("\"'”’)")[-1:] in {".", "?", "!"}
        return _LETTERS.sub(lambda part: _change(part.group(), first, last), word)

    def _change(part: str, first: bool, last: str) -> str:
        small = part.lower()
        if small in names or not (part.islower() or part.isupper() or first):
            return part
        other = pairs.get(small)
        if other is None and language == "english":
            other = _LENGTH.get(small) if _NUMBER.fullmatch(last) else _british_verb(small)
        if other is None:
            return part
        return other if part.islower() else other.upper() if part.isupper() else other.capitalize()

    return _WORD.sub(change, text)


def _british_verb(word: str) -> str | None:
    match = _NEW_VERB.fullmatch(word)
    return f"{match[1]}is{match[2]}" if match else None
