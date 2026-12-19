"""Which characters are typed on Windows and macOS."""
import unicodedata

from ..characters import NORMALISE

_KEPT = frozenset("LNPS")  # letters, numbers, punctuation and symbols


def typeable(text: str) -> str:
    """Only characters that apps store as one unit, so one Backspace deletes each of them."""
    composed = unicodedata.normalize("NFC", text.translate(NORMALISE))
    return "".join(filter(None, map(_keep, composed)))


def _keep(char: str) -> str:
    category = unicodedata.category(char)
    if category == "Zs":
        return " "
    return char if category[0] in _KEPT and ord(char) <= 0xFFFF else ""
