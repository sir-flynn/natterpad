"""What an AI agent may suggest. A web page it reads could steer it, and Natterpad types names into the user's windows,
terminals included. So a name can hold no line breaks or signs that mean something to a shell, everyday words stay as
they are, and what is typed must resemble what was said. This can't stop "git pull" from becoming "git push", so the
user is asked about each suggestion too.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from .common_words import is_common, is_everyday, is_joined
from .folding import fold
from .names import Name

MOST_NAMES = 200
MOST_HEARD = 400  # of all names together
LONGEST = 40
_MOST_WORDS = 5
_ALIKE = 0.5  # "es cos" and "scOS" are 0.9, "engine x" and "nginx" are 0.8
_LETTER = "[0-9A-Za-zÀ-ÖØ-öø-ɏ]"  # Latin ones only, as others can look the same
_NAME = re.compile(rf"{_LETTER}+(?:[ ._+-]{_LETTER}+)*\+{{0,2}}")
_HEARD = re.compile(rf"{_LETTER}+(?:[ .'’-]{_LETTER}+)*")
_SAFER = "The user can still add it with the `natterpad names add` command."


def check_name(name: object) -> str:
    text = _short_text(name, "name")
    if not _NAME.fullmatch(text) or not any(map(str.isalpha, text)):
        raise ValueError("a name can only hold Latin letters, numbers and single spaces, dots, underscores, plus signs "
                         "and hyphens between them, and needs a letter")
    if len(text) < 2 or is_joined(text):
        raise ValueError(f"{text} is made of everyday words, which would change whenever the user says them. {_SAFER}")
    return text


def check_room(entries: tuple[Name, ...], new_name: bool) -> None:
    """Whether the list can take one more."""
    if new_name and len(entries) >= MOST_NAMES or sum(len(entry.heard) for entry in entries) >= MOST_HEARD:
        raise ValueError(f"the list is full. It can hold {MOST_NAMES} names and {MOST_HEARD} ways to hear them. {_SAFER}")


def check_heard(heard: object, name: str) -> str:
    text = _short_text(heard, "heard_as")
    if not _HEARD.fullmatch(text) or sum(map(str.isalpha, text)) < 3:
        raise ValueError("what a name is heard as can only hold Latin letters, numbers and single spaces, dots, hyphens "
                         "and apostrophes between them, and needs at least 3 letters")
    words = re.split("[ .-]", text)
    if all(map(is_common, words)) or len(words) == 1 and is_everyday(text):
        raise ValueError(f'"{text}" is everyday English, so it would be changed whenever the user says it. {_SAFER}')
    if SequenceMatcher(None, _letters(text), _letters(name), autojunk=False).ratio() < _ALIKE:
        raise ValueError(f'"{text}" is not enough like {name} to be a mishearing of it. {_SAFER}')
    return text


def _short_text(value: object, what: str) -> str:
    if not isinstance(value, str) or len(value) > LONGEST or len(value.split(" ")) > _MOST_WORDS:
        raise ValueError(f"{what} must be a text of at most {LONGEST} characters and {_MOST_WORDS} words")
    return unicodedata.normalize("NFC", value).strip(" ")


def _letters(text: str) -> str:
    plain = unicodedata.normalize("NFD", fold(text))
    return "".join(filter(str.isalnum, plain))
