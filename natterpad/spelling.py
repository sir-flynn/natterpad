"""Writes words the British or the American way. The speech model mixes the two."""
import itertools
import math
import re
from functools import lru_cache

from . import spellings
from .names import load_names
from .settings import get

_WORD = re.compile(r"\S+")
_TITLE = re.compile(r"\s+[A-Z][a-z]")
_LETTERS = re.compile(r"[A-Za-z]+")
_NO_LETTERS = re.compile(r"([^A-Za-z]+)")
_NO_PROSE = re.compile(r"[@/\\_\d]|\.\w")  # an address, a file or a piece of code
_NEW_VERB = re.compile(r"(\w{2,}[^\Ws])iz(e[ds]?|ing|ers?|ations?)")  # "tokenize", but not "resize"
_BRITISH_VERB = re.compile(r"(\w{2,}[^\Wsaeiou])is(e[ds]?|ing|ers?|ations?)")
_NO_VERBS = set("adv comprom compr conc dem desp dev disgu enterpr exc exerc expert franch improv likew merchand otherw "
                "parad prec prem prom rev superv surpr telev treat".split())  # these end in "ise" in American too
_MOST_SPELLINGS = 4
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


def every_spelling(heard: str) -> list[str]:
    """What a name is heard as, and then its other spellings: the speech model writes "color way", and the user sees
    "colour way". All of them are changed to the name, so all of them have to be judged and shown.

    With many such words, only all British and all American, as each one more would double the number.
    """
    parts = _NO_LETTERS.split(heard.lower())
    british, american = ("".join(map(change, parts)) for change in (_british, _american))
    forms = [british, american]
    ways = [sorted({part, _british(part), _american(part)}) for part in parts]
    if math.prod(map(len, ways)) <= _MOST_SPELLINGS:
        forms = map("".join, itertools.product(*ways))
    return [heard, *(form for form in dict.fromkeys(forms) if form != heard.lower())]


def _british(word: str) -> str:
    """Whatever is around it, as are all of these for the other way."""
    if match := _NEW_VERB.fullmatch(word):
        return f"{match[1]}is{match[2]}"
    return _pairs("english").get(word) or {**_LENGTH, **_WHEELS}.get(word, word)


def _american(word: str) -> str:
    if (match := _BRITISH_VERB.fullmatch(word)) and word not in _pairs("american") and match[1] not in _NO_VERBS:
        return f"{match[1]}iz{match[2]}"
    others = {british: american for american, british in {**_LENGTH, **_WHEELS}.items()}
    return _pairs("american").get(word) or others.get(word, word)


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
