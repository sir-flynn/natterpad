"""How the user writes in each app, and to whom there, in a styles.txt next to their settings.

Without that file nothing changes. It can hold names of people, so what is in it is never logged.
"""
import logging
import re
from functools import lru_cache
from pathlib import Path

from .files import replace_file
from .settings import config_dir
from .user_files import lock, read_text, write_lines
from .writing_style import Style, same

log = logging.getLogger(__name__)

_HELP = ("# One style per line: the app, a comma and a person if it is only for them, then = and the style.\n"
         "# Changes are used from the next phrase. Take away the # to use one of these:\n"
         "# WhatsApp = no full stop\n"
         "# WhatsApp, Mum = no full stop, end with xx\n"
         "# WhatsApp, Sam = full stop\n")
_STOPS = {"full stop": True, "no full stop": False}  # the first is for one person where the app has none
_END = re.compile(r"end with\s+(.+)", re.IGNORECASE)
_ENDING = re.compile(r"[A-Za-z0-9 ]{1,10}")  # as typed in every app, and deleted alike by Cancel in each


def styles_file() -> Path:
    return config_dir() / "styles.txt"


def load() -> tuple[Style, ...]:
    """None of them if the file can't be read, so that nothing is added by mistake."""
    try:
        return _parse_all(styles_file().read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        return ()
    except (OSError, ValueError) as err:
        _warn(type(err).__name__)
        return ()


@lru_cache(maxsize=1)
def _warn(error: str) -> None:
    """Once, as the file is read again for every phrase."""
    log.warning("cannot read the writing styles (%s); using none", error)


@lru_cache(maxsize=1)
def _parse_all(text: str) -> tuple[Style, ...]:
    styles = []
    for number, line in enumerate(text.splitlines(), start=1):
        if line.strip() and not line.lstrip().startswith("#"):
            try:
                styles.append(parse(line))
            except ValueError as err:
                log.warning("line %d of styles.txt is not used: %s", number, err)
    return tuple(styles)


def parse(line: str) -> Style:
    """Raises ValueError with advice, which doesn't repeat the line."""
    where, _, how = line.rpartition("=")  # the last one, as a name can hold the sign itself
    app, comma, person = (part.strip() for part in where.partition(","))
    parts = [" ".join(part.split()) for part in how.split(",")]
    endings = [found[1] for part in parts if (found := _END.fullmatch(part))]
    stops = [_STOPS[part.casefold()] for part in parts if part.casefold() in _STOPS]
    if not same(app) or (comma and not same(person)) or len(endings) > 1 or len(set(stops)) > 1 \
            or len(endings) + len(stops) != len(parts):
        raise ValueError("write a style like this: WhatsApp, Mum = no full stop, end with xx")
    if endings and not person:
        raise ValueError("an ending needs a person, or everybody in the app would get it")
    if endings and not _ENDING.fullmatch(endings[0]):
        raise ValueError("an ending has 1 to 10 plain letters, digits or spaces")
    return Style(app, person, "".join(endings), all(stops))


def find(app: str, person: str = "") -> Style | None:
    """The one that counts, as somebody can have written several."""
    return next((style for style in reversed(load()) if _is_for(style, app, person)), None)


def save(style: Style) -> None:
    """In place of what the user had for the same app and person. Raises ValueError or OSError if it can't be done."""
    with lock(styles_file()):
        path = _create()
        others = [line for line in read_text(path).splitlines() if not _is_line_for(line, style)]
        write_lines(path, [*others, str(style)])


def _is_line_for(line: str, style: Style) -> bool:
    try:
        return not line.lstrip().startswith("#") and _is_for(parse(line), style.app, style.person)
    except ValueError:  # it is empty, or for the user to put right
        return False


def _is_for(style: Style, app: str, person: str) -> bool:
    return (same(style.app), same(style.person)) == (same(app), same(person))


def create_styles_file() -> Path:
    """Start the user's file with some examples, unless there is one already."""
    with lock(styles_file()):
        return _create()


def _create() -> Path:
    """The caller holds the lock. The file can be a link to where the user will keep it."""
    path = styles_file().resolve()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_file(path, _HELP)
    return path
