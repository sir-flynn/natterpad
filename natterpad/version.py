"""The version of this copy, and the one form that versions may have."""
import re
from typing import NamedTuple

VERSION = "0.2.1"  # the same as in pyproject.toml, which a test checks

_FORM = re.compile(r"(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})\.(0|[1-9]\d{0,3})", re.ASCII)


class Version(NamedTuple):
    major: int
    minor: int
    patch: int

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


def parse(text: object) -> Version:
    """Three plain numbers. Anything else, such as a pre-release, raises ValueError."""
    found = _FORM.fullmatch(text) if isinstance(text, str) else None
    if not found:
        raise ValueError("not a version such as 1.2.3")
    return Version(*map(int, found.groups()))


CURRENT = parse(VERSION)
