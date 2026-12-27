"""Names that are always written one way. A names.txt in the user's settings replaces the defaults."""
import logging
import re
import stat
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock

from .files import replace_file
from .folding import fold
from .settings import config_dir

log = logging.getLogger(__name__)

_HELP = ("# One name per line, written exactly as it should be typed. Changes are used from the next phrase.\n"
         "# If a name is often misheard, say how after it: scOS = scoss, es cos\n"
         "# To keep a word that you say twice, write it twice: Hello hello!")
DEFAULT_NAMES = ("scOS", "WhatsApp", "Natterpad", "GitHub", "YouTube")
_HEARD = re.compile(r"\s+=(?:\s+|$)")  # with spaces, as a name can hold the sign itself
_LOCK_SECONDS = 5


class Name(NamedTuple):
    name: str
    heard: tuple[str, ...] = ()  # what else the speech model writes for it

    def __str__(self) -> str:
        return f"{self.name} = {', '.join(self.heard)}" if self.heard else self.name


class Change(NamedTuple):
    before: Name | None
    after: Name


def names_file() -> Path:
    return config_dir() / "names.txt"


def read() -> tuple[Name, ...]:
    """The names and how they are misheard. Blank lines and lines starting with # are ignored."""
    try:
        return _parse_all(_text(names_file()))
    except FileNotFoundError:
        return tuple(map(Name, DEFAULT_NAMES))


def load() -> tuple[Name, ...]:
    """The same, but the defaults if the file can't be read."""
    try:
        return read()
    except (OSError, ValueError) as err:
        _warn(names_file(), type(err).__name__)
        return tuple(map(Name, DEFAULT_NAMES))


@lru_cache(maxsize=1)
def _warn(file: Path, error: str) -> None:
    """Once, as the names are read again for every word."""
    log.warning("cannot read %s (%s); using the default names", file, error)


def load_names() -> tuple[str, ...]:
    return tuple(entry.name for entry in load())


def create_names_file() -> Path:
    """Start the user's file from the defaults, unless there is one already."""
    path = names_file()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([_HELP, *DEFAULT_NAMES, ""]), encoding="utf-8")
    return path


def add(name: str, heard: Iterable[str] = ()) -> Change:
    """Add a name, or change its spelling if the letters are the same. What it is heard as adds to what is there."""
    with _lock():
        path = create_names_file()
        change = plan(name, heard)
        if change.after != change.before:
            _write(path, [*_lines_without(path, change.after.name), str(change.after)])
    return change


def plan(name: str, heard: Iterable[str] = ()) -> Change:
    """What add would do."""
    name = _tidy(name)
    if not name or name.startswith("#") or not any(map(str.isalnum, name)) or _HEARD.search(name):
        raise ValueError("a name needs at least one letter or number, and can't start with # or contain ' = '")
    forms = [_checked(form) for form in heard]
    if not all(map(str.isprintable, (name, *forms))):
        raise ValueError("a name can't hold characters that are invisible or turn the text around")
    entries = read()
    before = find(entries, name)
    _refuse_clashes(name, forms, [entry for entry in entries if not _same_name(entry.name, name)])
    known = list(before.heard) if before else []
    for form in forms:
        if not _same_name(form, name) and not any(_same(form, other) for other in known):
            known.append(form)
    return Change(before, Name(name, tuple(known)))


def remove(name: str, heard: Iterable[str] = ()) -> Name:
    """Remove a name, or only some of what it is heard as. Returns what there was."""
    name = _tidy(name)
    forms = [_tidy(form) for form in heard]
    with _lock():
        path = create_names_file()
        before = find(read(), name)
        if before is None:
            raise ValueError("this name is not in the list")
        for form in forms:
            if not any(_same(form, known) for known in before.heard):
                raise ValueError(f"{before.name} has no {form} in the list")
        kept = tuple(known for known in before.heard if not any(_same(known, form) for form in forms))
        _write(path, [*_lines_without(path, name), *([str(Name(before.name, kept))] if forms else [])])
    return before


@lru_cache(maxsize=1)
def _parse_all(text: str) -> tuple[Name, ...]:
    return tuple(name for line in text.splitlines() if (name := _parse(line)))


def _parse(line: str) -> Name | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    name, *heard = _HEARD.split(line, maxsplit=1)
    return Name(name, tuple(form for part in "".join(heard).split(",") if (form := _tidy(part))))


def find(entries: tuple[Name, ...], name: str) -> Name | None:
    """With all that it is heard as, if someone wrote it on several lines."""
    found = [entry for entry in entries if _same_name(entry.name, name)]
    return Name(found[-1].name, tuple(form for entry in found for form in entry.heard)) if found else None


def _refuse_clashes(name: str, forms: list[str], others: list[Name]) -> None:
    for other in others:
        if any(_same_name(name, known) for known in other.heard):
            raise ValueError(f"{name} is already in the list as a way that {other.name} is heard")
        for form in forms:
            if _same_name(form, other.name) or any(_same(form, known) for known in other.heard):
                raise ValueError(f"{form} already stands for {other.name}")


def _checked(form: str) -> str:
    form = _tidy(form)
    if sum(map(str.isalnum, form)) < 2 or "," in form:
        raise ValueError("what a name is heard as needs at least two letters, and can't contain a comma")
    return form


def _tidy(text: str) -> str:
    return " ".join(text.split())


def _same_name(one: str, other: str) -> bool:
    """A name is also found without its dots and spaces, or with others. A mark at its end makes no other name of it."""
    return fold(one.rstrip("?!")) == fold(other.rstrip("?!"))


def _same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeError:
        raise ValueError(f"{path.name} can't be read as text, so it was left as it is") from None


def _lines_without(path: Path, name: str) -> list[str]:
    return [line for line in _text(path).splitlines() if not ((entry := _parse(line)) and _same_name(entry.name, name))]


def _lock() -> FileLock:
    """Keeps an AI agent and the `natterpad` command from undoing each other."""
    config_dir().mkdir(parents=True, exist_ok=True)
    return FileLock(names_file().with_suffix(".lock"), timeout=_LOCK_SECONDS)


def _write(path: Path, lines: list[str]) -> None:
    """The file can be a link into a folder where the user keeps all of their settings."""
    path = path.resolve()
    replace_file(path, "\n".join([*lines, ""]), stat.S_IMODE(path.stat().st_mode))
