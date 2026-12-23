"""What AI agents ask to change in the list of names. Nothing of it is used until the user says yes in the window.

An agent can only add a question here, and can't answer, change or withdraw one. The user is asked about the oldest
first, so that another question never takes the place of the one that they are reading.
"""
import json
import secrets
import time
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock

from . import names, settings
from .files import replace_file

MOST_WAITING = 5
_KEPT = 24 * 3600.0  # seconds that a question waits, and that a no counts for
_SHOWN = 60.0  # seconds that the window can still say what the last answer did
_LOCK_SECONDS = 5
_NOT_ANSWERED = "Nothing was changed."


class Suggestion(NamedTuple):
    """Without heard, it is only about how the name is written."""
    id: str
    at: float
    forget: bool
    name: str
    heard: str

    @property
    def wish(self) -> tuple[bool, str, str]:
        return self.forget, self.name, self.heard.casefold()


class _Saved(NamedTuple):
    waiting: list[Suggestion]
    refused: list[Suggestion]
    last: tuple[float, str]  # what the last answer did, and when


def suggestions_file() -> Path:
    return settings.config_dir() / "suggestions.json"


def waiting() -> list[Suggestion]:
    """The oldest first."""
    return _load().waiting


def last_answer() -> str:
    """What it did, until the user has seen it. A second click in the same place can so not answer the next question."""
    return _load().last[1]


def suggest(name: str, heard: str = "", forget: bool = False) -> None:
    """Raises ValueError if the user can't be asked this now."""
    new = Suggestion(secrets.token_hex(8), time.time(), forget, name, heard)
    with _lock():
        saved = _load()
        if any(new.wish == refused.wish for refused in saved.refused):
            raise ValueError("the user has said no to this. Don't ask again")
        if any(new.wish == other.wish for other in saved.waiting):
            return
        if len(saved.waiting) >= MOST_WAITING:
            raise ValueError(f"{MOST_WAITING} suggestions already wait for the user's answer")
        _save(saved._replace(waiting=[*saved.waiting, new]))


def answer(number: str, yes: bool) -> None:
    """Does nothing if this question is no longer open. Raises ValueError or OSError if a yes can't be carried out."""
    with _lock():
        saved = _load()
        asked = next((other for other in saved.waiting if other.id == number), None)
        if not asked:
            return
        done = _carry_out(asked) if yes else _NOT_ANSWERED
        refused = [*saved.refused, *([] if yes else [asked._replace(at=time.time())])]
        _save(_Saved([other for other in saved.waiting if other is not asked], refused, (time.time(), done)))


def go_on() -> None:
    """The user has seen what the last answer did."""
    with _lock():
        _save(_load()._replace(last=(0.0, "")))


def _carry_out(asked: Suggestion) -> str:
    if asked.forget:
        names.remove(asked.name)
        return f"{asked.name} is no longer corrected."
    names.add(asked.name, [asked.heard] if asked.heard else [])
    if asked.heard:
        return f"From your next phrase, “{asked.heard}” is typed as {asked.name}."
    return f"From your next phrase, the name is written as {asked.name}."


def _load() -> _Saved:
    """Without what is too old. Nothing if it is damaged, so that nothing is asked or answered either."""
    try:
        data = json.loads(suggestions_file().read_text(encoding="utf-8"))
        at, done = data["last"]
        return _Saved(*(_recent(data[part]) for part in ("waiting", "refused")),
                      (at, str(done)) if 0 <= time.time() - at < _SHOWN else (0.0, ""))
    except (OSError, ValueError, TypeError, LookupError, RecursionError):
        return _Saved([], [], (0.0, ""))


def _recent(rows: list) -> list[Suggestion]:
    found = [Suggestion(str(id), float(at), bool(forget), str(name), str(heard))
             for id, at, forget, name, heard in rows]
    return [one for one in found if 0 <= time.time() - one.at < _KEPT]


def _save(saved: _Saved) -> None:
    replace_file(suggestions_file(), json.dumps(saved._asdict()))


def _lock() -> FileLock:
    path = suggestions_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    return FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS)
