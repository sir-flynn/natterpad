"""What the user says twice on purpose. A line of names.txt that is one word twice keeps both, also when stuttered."""
import re
from functools import lru_cache

from .folding import plain_word
from .names import Name, load

_TWICE = re.compile(r"([\w'’]+)[,.?!]? \1([.?!]?)", re.IGNORECASE)
_TO_SOMEBODY = r"(?-i:(?!I\b)[A-Z][a-z])|(?:all|both|every(?:one|body)|folks|team|there)\b"


def is_twice(name: str) -> bool:
    return _TWICE.fullmatch(name) is not None


def is_saying(name: str) -> bool:
    """Ordinary words such as "Hello hello!", unlike the name "Duran Duran"."""
    match = _TWICE.fullmatch(name)
    return match is not None and bool(match[2] or name.split()[1][0].islower())


def is_said_twice(word: str) -> bool:
    return plain_word(word) in _words(load())


def write_sayings(text: str) -> str:
    """Give a saying its own mark where it opens a sentence and stands alone, so not in "Hello, hello, Sam"."""
    for name, pattern in _patterns(load()):
        text = pattern.sub(lambda match: name + match[1].upper(), text)
    return text


@lru_cache(maxsize=1)
def _words(entries: tuple[Name, ...]) -> frozenset[str]:
    return frozenset(plain_word(match[1]) for entry in entries if (match := _TWICE.fullmatch(entry.name)))


@lru_cache(maxsize=1)
def _patterns(entries: tuple[Name, ...]) -> list[tuple[str, re.Pattern[str]]]:
    found = [(entry.name, _TWICE.fullmatch(entry.name)) for entry in entries if is_saying(entry.name)]
    return [(name, _pattern(re.escape(match[1]))) for name, match in found if match[2]]


def _pattern(word: str) -> re.Pattern[str]:
    """Not if it is said a third time, or asked. The next word gets a capital, unless it is one such as scOS."""
    return re.compile(rf"(?:^|(?<=[.?!] )){word}[,.?!]?[ -]{word}(?:[.!](?!\.)|,(?! (?:{_TO_SOMEBODY}))|$)"
                      rf"(?! {word}\b)((?-i: [a-z](?=[a-z'’]*(?:\W|$)))?)", re.IGNORECASE)
