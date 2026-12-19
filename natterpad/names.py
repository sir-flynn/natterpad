"""Names that are always written one way. A names.txt in the user's settings replaces the defaults."""
import logging
import os
from pathlib import Path

from .settings import config_dir

log = logging.getLogger(__name__)

_HELP = "# One name per line, written exactly as it should be typed. Changes are used from the next phrase."
DEFAULT_NAMES = ("scOS", "WhatsApp", "Natterpad", "GitHub", "YouTube")


def names_file() -> Path:
    return config_dir() / "names.txt"


def load_names() -> tuple[str, ...]:
    """One name per line. Blank lines and lines starting with # are ignored."""
    path = names_file()
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return DEFAULT_NAMES
    except (OSError, UnicodeError) as err:
        log.warning("cannot read %s (%s); using the default names", path, type(err).__name__)
        return DEFAULT_NAMES
    lines = (line.strip() for line in text.splitlines())
    return tuple(line for line in lines if line and not line.startswith("#"))


def create_names_file() -> Path:
    """Start the user's file from the defaults, unless there is one already."""
    path = names_file()
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join([_HELP, *DEFAULT_NAMES, ""]), encoding="utf-8")
    return path


def add(name: str) -> str:
    """Add a name, or change its spelling if only the capitals differ."""
    name = " ".join(name.split())
    if not name or name.startswith("#") or not any(map(str.isalnum, name)):
        raise ValueError("a name needs at least one letter or number, and can't start with #")
    path = create_names_file()
    _write(path, [*_lines_without(path, name), name])
    return name


def remove(name: str) -> str:
    path = create_names_file()
    kept = _lines_without(path, name)
    if len(kept) == len(_lines(path)):
        raise ValueError(f"{name} is not in the list")
    _write(path, kept)
    return name


def _lines(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8-sig").splitlines()


def _lines_without(path: Path, name: str) -> list[str]:
    return [line for line in _lines(path) if line.strip().casefold() != name.strip().casefold()]


def _write(path: Path, lines: list[str]) -> None:
    temporary = path.with_suffix(".tmp")  # a failed write must not empty the list
    temporary.write_text("\n".join([*lines, ""]), encoding="utf-8")
    os.replace(temporary, path)
