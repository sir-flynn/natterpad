"""Names that are always written one way. A names.txt in the user's settings replaces the defaults."""
import logging
import os
import re
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock

from .settings import config_dir

log = logging.getLogger(__name__)

_HELP = ("# One name per line, written exactly as it should be typed. Changes are used from the next phrase.\n"
         "# If a name is often misheard, say how after it: scOS = scoss, es cos")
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
        lines = _lines(names_file())
    except FileNotFoundError:
        return tuple(map(Name, DEFAULT_NAMES))
    return tuple(name for line in lines if (name := _parse(line)))


def load() -> tuple[Name, ...]:
    """The same, but the defaults if the file can't be read."""
    try:
        return read()
    except (OSError, ValueError) as err:
        log.warning("cannot read %s (%s); using the default names", names_file(), type(err).__name__)
        return tuple(map(Name, DEFAULT_NAMES))


def load_names() -> tuple[str, ...]:
    return tuple(entry.name for entry in load())


def create_names_file() -> Path:
    """Start the user's file from the defaults, unless there is one already."""
    path = names_file()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([_HELP, *DEFAULT_NAMES, ""]), encoding="utf-8")
    return path


def add(name: str, heard: Iterable[str] = (), most: int | None = None) -> Change:
    """Add a name, or change its spelling if only the capitals differ. What it is heard as adds to what is there.

    With most, a new name is refused once there are that many.
    """
    name = _tidy(name)
    if not name or name.startswith("#") or not any(map(str.isalnum, name)) or _HEARD.search(name):
        raise ValueError("a name needs at least one letter or number, and can't start with # or contain ' = '")
    forms = [_checked(form) for form in heard]
    with _lock():
        path = create_names_file()
        entries = read()
        before = _find(entries, name)
        others = [entry for entry in entries if not _same(entry.name, name)]
        if before is None and most is not None and len(entries) >= most:
            raise ValueError(f"there are already {len(entries)} names, and no more than {most} can be added this way")
        _refuse_clashes(name, forms, others)
        known = list(before.heard) if before else []
        for form in forms:
            if not any(_same(form, other) for other in (name, *known)):
                known.append(form)
        after = Name(name, tuple(known))
        if after != before:
            _write(path, [*_lines_without(path, name), str(after)])
    return Change(before, after)


def remove(name: str, heard: Iterable[str] = ()) -> Name:
    """Remove a name, or only some of what it is heard as. Returns what there was."""
    name = _tidy(name)
    forms = [_tidy(form) for form in heard]
    with _lock():
        path = create_names_file()
        before = _find(read(), name)
        if before is None:
            raise ValueError(f"{name} is not in the list")
        for form in forms:
            if not any(_same(form, known) for known in before.heard):
                raise ValueError(f"{before.name} has no {form} in the list")
        kept = tuple(known for known in before.heard if not any(_same(known, form) for form in forms))
        _write(path, [*_lines_without(path, name), *([str(Name(before.name, kept))] if forms else [])])
    return before


def _parse(line: str) -> Name | None:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    name, *heard = _HEARD.split(line, maxsplit=1)
    return Name(name, tuple(form for part in "".join(heard).split(",") if (form := _tidy(part))))


def _find(entries: tuple[Name, ...], name: str) -> Name | None:
    """With all that it is heard as, if someone wrote it on several lines."""
    found = [entry for entry in entries if _same(entry.name, name)]
    return Name(found[-1].name, tuple(form for entry in found for form in entry.heard)) if found else None


def _refuse_clashes(name: str, forms: list[str], others: list[Name]) -> None:
    for other in others:
        if any(_same(name, known) for known in other.heard):
            raise ValueError(f"{name} is already in the list as a way that {other.name} is heard")
        for form in forms:
            if any(_same(form, taken) for taken in (other.name, *other.heard)):
                raise ValueError(f"{form} already stands for {other.name}")


def _checked(form: str) -> str:
    form = _tidy(form)
    if sum(map(str.isalnum, form)) < 2 or "," in form:
        raise ValueError("what a name is heard as needs at least two letters, and can't contain a comma")
    return form


def _tidy(text: str) -> str:
    return " ".join(text.split())


def _same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeError:
        raise ValueError(f"{path.name} can't be read as text, so it was left as it is") from None


def _lines_without(path: Path, name: str) -> list[str]:
    return [line for line in _lines(path) if not ((entry := _parse(line)) and _same(entry.name, name))]


def _lock() -> FileLock:
    """Keeps an AI agent and the `natterpad` command from undoing each other."""
    config_dir().mkdir(parents=True, exist_ok=True)
    return FileLock(names_file().with_suffix(".lock"), timeout=_LOCK_SECONDS)


def _write(path: Path, lines: list[str]) -> None:
    temporary = path.with_suffix(".tmp")  # a failed write must not empty the list
    temporary.write_text("\n".join([*lines, ""]), encoding="utf-8")
    os.replace(temporary, path)
