"""How somebody writes in one app, or to one person there: whether a message keeps its full stop, and what ends it."""
import re
from typing import NamedTuple

from .page_title import site
from .trail import without_stop

_BOX = re.compile(r"(?:type a message|type|write|message) to (.+)", re.IGNORECASE)  # what chat apps call the text box
_DIRECTION = re.compile("[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]")  # invisible marks that apps put around names


class Style(NamedTuple):
    app: str
    person: str | None = ""  # empty for everybody in this app, and None if it can't be told who it is
    ending: str = ""  # only for a person, as everybody else would get it too
    full_stop: bool = True

    def __str__(self) -> str:
        """As a line of styles.txt."""
        how = [*(["no full stop"] if not self.full_stop else []), *([f"end with {self.ending}"] if self.ending else [])]
        how = how or ["full stop"]
        return f"{f'{self.app}, {self.person}' if self.person else self.app} = {', '.join(how)}"


def styled(text: str, style: Style) -> str:
    """The same words. Only a full stop at the very end can go, and only the user's own ending is added."""
    words = text.rstrip()
    if not words:
        return text
    if not style.full_stop:
        words = without_stop(words)
    ending = style.ending.casefold().split()
    if ending and without_stop(words).casefold().split()[-len(ending):] != ending:  # it may have been said
        words += f" {style.ending}"
    return words + text[len(text.rstrip()):]


def in_app(styles: tuple[Style, ...], app: str, title: str) -> tuple[Style, ...]:
    names = {same(app), same(site(app, title))}
    return tuple(style for style in styles if same(style.app) in names)


def pick(styles: tuple[Style, ...], box: str) -> Style | None:
    """The one for the person that the text box is named after, or else the one for the app. Never another person's."""
    by_person = {same(style.person): style for style in styles}
    return by_person.get(same(person_in(box))) or by_person.get("")


def may_be_same_chat(one: Style, other: Style) -> bool:
    """False if they are certainly for different ones."""
    return same(one.app) == same(other.app) and (
        one.person is None or other.person is None or same(one.person) == same(other.person))


def person_in(box: str) -> str:
    """Whom the text box is named after, without direction marks. Empty if unknown."""
    found = _BOX.fullmatch(box.strip())
    return _DIRECTION.sub("", found[1]) if found else ""


def same(name: str) -> str:
    """Equal for names that differ only in capitals, extra spaces and invisible direction marks."""
    return " ".join(_DIRECTION.sub("", name).lower().split())
