"""What an AI agent may suggest. A web page it reads could steer it, and Natterpad types names into the user's windows,
terminals included. So a name can hold no line breaks or signs that mean something to a shell, and single everyday words
and "do not" stay as they are. The user is asked about everything else, as no rule can stop "git push" for "git pull".
"""
import re
import unicodedata

from .common_words import is_common, split_words, turns_around
from .names import Name
from .sayings import is_twice
from .spelling import every_spelling

MOST_NAMES = 200
MOST_HEARD = 400  # of all names together
LONGEST = 40
_MOST_WORDS = 5
_LETTER = "[0-9A-Za-zÀ-ÖØ-öø-ɏ]"  # Latin ones only, as others can look the same
_NAME = re.compile(rf"{_LETTER}+(?:[ ._+-]{_LETTER}+)*\+{{0,2}}")
_BETWEEN = re.compile("[ .-]")
_HEARD = re.compile(rf"{_LETTER}+(?:[ .'’-]{_LETTER}+)*")
_SAFER = "The user can still add it with the `natterpad names add` command."


def check_characters(name: object, what: str) -> str:
    """What any name needs. what is what the agent calls it."""
    text = _short_text(name, what)
    if not _NAME.fullmatch(text) or not any(map(str.isalpha, text)):
        raise ValueError(f"the {what} can only hold Latin letters, numbers and single spaces, dots, underscores, plus "
                         "signs and hyphens between them, and needs a letter")
    if len(text) < 2:
        raise ValueError(f"the {what} needs at least two characters")
    return text


def check_name(name: object) -> str:
    text = check_characters(name, "name")
    _refuse_twice(text)
    _check_words(text, split_words(text) or _opposites(re.split("[ ._+-]", text)))
    return text


def check_room(entries: tuple[Name, ...], new_name: bool) -> None:
    """Whether the list can take one more."""
    if new_name and len(entries) >= MOST_NAMES or sum(len(entry.heard) for entry in entries) >= MOST_HEARD:
        raise ValueError(f"the list is full. It can hold {MOST_NAMES} names and {MOST_HEARD} ways to hear them. {_SAFER}")


def check_heard(heard: object) -> str:
    text = _short_text(heard, "heard_as")
    if not _HEARD.fullmatch(text) or sum(map(str.isalpha, text)) < 3:
        raise ValueError("what a name is heard as can only hold Latin letters, numbers and single spaces, dots, hyphens "
                         "and apostrophes between them, and needs at least 3 letters")
    _refuse_twice(text)
    for form in every_spelling(text):
        words = _BETWEEN.split(form)
        _check_words(form, words if all(map(is_common, words)) else _opposites(words))
    return text


def everyday_words(name: str, heard: str) -> list[str]:
    """Those that the user should know of, as ordinary sentences would change."""
    forms = every_spelling(heard) if heard else []
    return list(dict.fromkeys([word for form in forms for word in _BETWEEN.split(form) if is_common(word)]
                              + split_words(name)))


def _refuse_twice(text: str) -> None:
    if is_twice(text):
        raise ValueError(f"a word said twice would keep the user's stutters too. {_SAFER}")


def _opposites(words: list[str]) -> list[str]:
    return list(filter(turns_around, words))


def _check_words(text: str, everyday: list[str]) -> None:
    """everyday is all of its words, or only those that mean "not" if one of them is something else."""
    if _opposites(everyday):
        raise ValueError(f'"{text}" can be read as words with "{_opposites(everyday)[0]}", and changing those could turn '
                         f"a sentence around. {_SAFER}")
    if len(everyday) == 1:
        raise ValueError(f'"{text}" is everyday English, so it would be changed whenever the user says it. {_SAFER}')


def _short_text(value: object, what: str) -> str:
    if not isinstance(value, str) or len(value) > LONGEST or len(value.split(" ")) > _MOST_WORDS:
        raise ValueError(f"{what} must be a text of at most {LONGEST} characters and {_MOST_WORDS} words")
    return unicodedata.normalize("NFC", value).strip(" ")
