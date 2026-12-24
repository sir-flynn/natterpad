"""Says in plain words how a name differs from what is heard, as "rn" and "m", or "I" and "l", look much the same."""
import re
import unicodedata
from difflib import SequenceMatcher

_MOST = 3
_PLAIN = {"I": "a capital i", "l": "a small L", "1": "the number 1", "0": "the number 0", "O": "a capital o"}
_ADDRESS = re.compile(r"\w\.(?!(?:jsx?|tsx?)\b)[^\W\d_]{2,}(?!\S)", re.IGNORECASE)  # but not Node.js


def differences(heard: str, name: str) -> str:
    """One short sentence. Spaces and capitals are left out, unless a capital looks like another letter."""
    one, two = (text.replace(" ", "") for text in (heard, name))
    steps = [(one[a:b], two[c:d]) for kind, a, b, c, d in
             SequenceMatcher(None, one.casefold(), two.casefold(), autojunk=False).get_opcodes() if kind != "equal"]
    if not steps:
        return "Different: only spaces or capitals."
    if len(steps) > _MOST:
        return "Different: much of it, so compare each letter."
    return f"Different: {', '.join(_say(*step) for step in steps)}."


def describe_letters(name: str) -> str:
    """Which are capitals or numbers, as a font can hide that."""
    groups = (("Capital letters", filter(str.isupper, name)), ("Numbers", filter(str.isdigit, name)),
              ("Not in the English alphabet", (_show(char) for char in name if not char.isascii())))
    parts = [f"{title}: {', '.join(found)}." for title, letters in groups if (found := list(letters))]
    return " ".join(["In the name:", *parts]) if parts else "In the name: no capitals or numbers."


def is_address(text: str) -> bool:
    return _ADDRESS.search(text) is not None


def _say(before: str, after: str) -> str:
    if not after:
        return f"{_show(before)} is left out"
    return f"{_show(before)} becomes {_show(after)}" if before else f"{_show(after)} is added"


def _show(text: str) -> str:
    """With what it is, for a single letter that looks like another one."""
    if len(text) > 1 or text.isascii() and text not in _PLAIN:
        return f"“{text}”"
    return f"“{text}” ({_PLAIN.get(text) or unicodedata.name(text, 'unknown').lower().removeprefix('latin ')})"
