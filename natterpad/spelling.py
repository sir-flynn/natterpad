"""Writes words the British or the American way. The speech model mixes the two."""
import re
from functools import lru_cache

from . import spellings
from .names import load_names
from .settings import get

_WORD = re.compile(r"\S+")
_TITLE = re.compile(r"\s+[A-Z][a-z]")
_LETTERS = re.compile(r"[A-Za-z]+")
_NO_PROSE = re.compile(r"[@/\\_\d]|\.\w")  # an address, a file or a piece of code
_NEW_VERB = re.compile(r"(\w{2,}[^\Ws])iz(e[ds]?|ing|ers?|ations?)")  # "tokenize", but not "resize"
_BRITISH_VERB = re.compile(_NEW_VERB.pattern.replace("iz", "is"))
_NUMBER = re.compile(r"[\d.,]*\d|one|two|three|four|five|six|seven|eight|nine|ten|\w+teen|eleven|twelve|\w+ty|"
                     r"hundred|thousand|million|few|square|cubic", re.IGNORECASE)
_LENGTH = {"meter": "metre", "meters": "metres"}  # otherwise, it could be a parking meter
_WHEELS = {"tires": "tyres"}
_TIRING = {"he", "she", "it", "that", "this", "who", "which", "never", "always", "often", "soon", "quickly", "easily"}
_NAMES = {"gray", "belize"}  # also at the start of a sentence


@lru_cache(maxsize=2)
def _pairs(language: str) -> dict[str, str]:
    british = language == "english"
    lines = (spellings.TO_BRITISH if british else spellings.TO_AMERICAN).split("\n")
    return dict(line.split() for line in lines if line)


def respell(text: str, before: str = ".") -> str:
    """The text in the spelling of the language setting.

    before is the word that comes before it. A word with a capital in the middle of a sentence is a name, such as the
    World Health Organization, so it stays. So does one at the start before another capital, such as Labor Day.
    """
    language = get("language")
    pairs = _pairs(language)
    names = {word.lower() for name in load_names() for word in _LETTERS.findall(name)}

    def change(match: re.Match[str]) -> str:
        nonlocal before
        word, last = match.group(), before
        before = word
        if _NO_PROSE.search(word):
            return word
        first = _ends(last) and (_ends(word) or not _TITLE.match(text, match.end()))
        return _LETTERS.sub(lambda part: _change(part.group(), first, last), word)

    def _change(part: str, first: bool, last: str) -> str:
        small = part.lower()
        if small in names or not (part.islower() or part.isupper() or first and small not in _NAMES):
            return part
        other = pairs.get(small)
        if other is None and language == "english":
            other = _by_context(small, last)
        if other is None:
            return part
        return other if part.islower() else other.upper() if part.isupper() else other.capitalize()

    return _WORD.sub(change, text)


def both_ways(word: str) -> set[str]:
    """The word in small letters, as it is spelled now and in British and American, whatever is around it."""
    word = word.lower()
    ways = {word}
    for pairs in (_pairs("english"), _pairs("american"), _LENGTH, _WHEELS):
        ways.add(pairs.get(word, word))
    for pairs in (_LENGTH, _WHEELS):  # these have no list for the other way
        ways |= {other for other, way in pairs.items() if way == word}
    for verb, letters in ((_NEW_VERB, "is"), (_BRITISH_VERB, "iz")):
        if match := verb.fullmatch(word):
            ways.add(f"{match[1]}{letters}{match[2]}")
    return ways


def _ends(word: str) -> bool:
    """Whether a sentence ends with it."""
    return word.rstrip("\"'”’)")[-1:] in {".", "?", "!"}


def _by_context(word: str, last: str) -> str | None:
    if word in _LENGTH:
        return _LENGTH[word] if _NUMBER.fullmatch(last) else None
    if word in _WHEELS:
        return None if last.lower() in _TIRING else _WHEELS[word]
    match = _NEW_VERB.fullmatch(word)
    return f"{match[1]}is{match[2]}" if match else None
