"""Points out what is easily taken for something else in a text that an AI agent wrote, such as paypa1.com."""
import unicodedata

_MOST = 2
_DIGITS = {"0": "the number 0", "1": "the number 1"}


def look_closely(text: str) -> list[str]:
    """One sentence for each place, as plain characters."""
    found = [f"Look closely: character {number} of “{text}” is {what}."
             for number, char in enumerate(text, 1)
             if (what := _what(char, before=text[number - 2:number - 1], after=text[number:number + 1]))]
    return found if len(found) <= _MOST else [*found[:_MOST - 1], f"{len(found) - _MOST + 1} more are unusual too."]


def _what(char: str, before: str, after: str) -> str:
    if not char.isascii():
        return unicodedata.name(char, "an unknown sign").lower()
    if char in _DIGITS and (before.isalpha() or after.isalpha()):
        return _DIGITS[char]
    if char == "I" and before.islower():
        return "a capital i"
    if char == "l" and before.isupper() and not after.islower():
        return "a small L"
    return ""
