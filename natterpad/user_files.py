"""For the files that both the user and Natterpad change: the names, the writing styles, and questions about them."""
import stat
from pathlib import Path

from filelock import FileLock

from .files import replace_file

_LOCK_SECONDS = 5


def lock(path: Path) -> FileLock:
    """Keeps an AI agent, the window and the `natterpad` command from undoing each other."""
    path.parent.mkdir(parents=True, exist_ok=True)
    return FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS)


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeError:
        raise ValueError(f"{path.name} can't be read as text, so it was left as it is") from None


def write_lines(path: Path, lines: list[str]) -> None:
    """The file can be a link into a folder where the user keeps all of their settings."""
    path = path.resolve()
    replace_file(path, "\n".join([*lines, ""]), stat.S_IMODE(path.stat().st_mode))
