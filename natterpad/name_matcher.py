"""Finds the names in a text, also where they are split up or misheard, and writes them as the user wants them."""
import itertools
import re
from functools import lru_cache
from typing import NamedTuple

from .folding import fold
from .names import Name, load
from .spelling import both_ways

_SPELLED_OUT = 4  # letters; fewer could be a list, such as "A, B, C"
# The speech model doesn't know this word, and writes "Nutterpad", "natapad", "Natto Pad" or "Netopad". In two words,
# it needs both of the letters t, as "Nate" and "NATO" can come before "pad".
_HEARD_AS = {"Natterpad": r"n[aeu](?:tt?(?:er|or|[aeo]h?)|tt(?:er|or|[ao]h?)[ -])pad"}
_SHARED = {"Natterpad": "pad"}  # what all of those have in common
_NO_LETTERS = re.compile(r"([^A-Za-z]+)")


class _Form(NamedTuple):
    folded: str  # a text that doesn't have this, once it is folded too, can't match the pattern
    pattern: str
    name: str


def spell_names(text: str) -> str:
    folded = fold(text)
    present = tuple(form for form in _forms(load()) if form.folded in folded)
    if not present:
        return text
    return _pattern(present).sub(lambda match: present[match.lastindex - 1].name, text)


@lru_cache(maxsize=1)
def _forms(entries: tuple[Name, ...]) -> list[_Form]:
    """The longest first, so that no name is taken for a part of another."""
    found = [(len(entry.name), _Form(_SHARED.get(entry.name) or fold(entry.name), _spelling_pattern(entry.name),
                                     entry.name)) for entry in entries]
    found += [(len(form), _Form(fold(form), _heard_pattern(form), entry.name))
              for entry in entries for heard in entry.heard for form in _spellings(heard)]
    return [form for _, form in sorted(found, key=lambda item: -item[0])]


@lru_cache(maxsize=32)
def _pattern(forms: tuple[_Form, ...]) -> re.Pattern[str]:
    """One for all of them, so that no name is changed again by what another is heard as."""
    return re.compile("|".join(f"({form.pattern})" for form in forms), re.IGNORECASE)


def _spellings(heard: str) -> list[str]:
    """As the speech model writes it, and as the user then sees it: "color way" and "colour way"."""
    parts = [sorted(both_ways(part)) if part.isalpha() else [part] for part in _NO_LETTERS.split(heard)]
    return ["".join(choice) for choice in itertools.product(*parts)]


def _spelling_pattern(name: str) -> str:
    """Match a name in any case, also split up as in "What's app" or "S.C.O.S", or spelled out as "S -C, -O -S"."""
    letters = r"[.'’ -]?".join(map(re.escape, name))
    if len(name) >= _SPELLED_OUT and name.isalnum():
        letters = f"(?:{letters}|{r"[.,'’ -]{1,3}".join(name)})"
    if name in _HEARD_AS:
        letters = f"(?:{letters}|{_HEARD_AS[name]})"
    return rf"(?<![A-Za-z])(?<![A-Za-z]['’]){letters}(?![A-Za-z])"


def _heard_pattern(form: str) -> str:
    """Match what the user says a name is heard as, in any case and only as whole words."""
    words = "[ -]+".join(map(re.escape, form.split()))
    return rf"(?<!\w)(?<!\w['’]){words}(?!\w)"
