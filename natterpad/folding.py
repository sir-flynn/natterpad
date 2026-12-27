"""Which texts a name's pattern takes for the same, whatever their capitals and what is between the letters."""
import re


class _Folded(dict):
    """What str.translate makes of each character: one form for all that a pattern takes for the same."""

    def __missing__(self, code: int) -> str:
        self[code] = "i" if chr(code) in "ıİ" else chr(code).casefold()[:1]
        return self[code]


_FOLDED = _Folded(dict.fromkeys(map(ord, ".,'’ -")))  # these can be between the letters of a name, so they go


def fold(text: str) -> str:
    """Two texts that a name's pattern could take for the same give the same."""
    return text.translate(_FOLDED)


def plain_word(text: str) -> str:
    """To see if a word was said again, whatever its capitals and marks."""
    return re.sub(r"[^a-z0-9']", "", text.lower().replace("’", "'"))
