"""What AI agents ask to change in the list of names, and what Natterpad asks about words that are often said twice.
Nothing of it is used until the user says yes in the window.

An agent can only add a question here, and can't answer, change or withdraw one. The user is asked about the oldest
first, so that another question never takes the place of the one that they are reading.
"""
import json
import secrets
import time
import unicodedata
from pathlib import Path
from typing import NamedTuple

from filelock import FileLock

from . import names, settings
from .files import replace_file
from .folding import fold
from .name_rules import check_heard, check_name
from .sayings import is_twice
from .spelling import every_spelling

MOST_WAITING = 5
_KEPT = 24 * 3600.0  # seconds that a question waits, and that a no to an agent counts for
_SHOWN = 60.0  # seconds that the window can still say what the last answer did
_LONGEST_SAYING = 60  # characters
_MOST_REFUSED = 300  # that are remembered, the newest
_LOCK_SECONDS = 5
_UNCHANGED = "Nothing was changed."
_ALREADY = "This change was already made, and it stays."  # by the user, or by a yes after which the disk was full
_LONGEST_FILE, _LONGEST_TEXT = 64 * 1024, 400  # characters; what Natterpad writes is far shorter


class Suggestion(NamedTuple):
    """Without heard, it is only about how the name is written."""
    id: str
    at: float
    forget: bool
    name: str
    heard: str

    @property
    def is_own(self) -> bool:
        """Asked by Natterpad itself, as agents can't suggest a word that is said twice."""
        return not self.forget and not self.heard and is_twice(self.name)

    def is_like(self, other: "Suggestion") -> bool:
        """Whether it would change the same words to the same letters, whatever the capitals and signs.

        Never between an agent's and Natterpad's own, as the answer would tell the agent what the user says.
        """
        if self.is_own != other.is_own:
            return False
        one, two = (set(map(fold, every_spelling(suggestion.heard))) for suggestion in (self, other))
        return self.forget == other.forget and fold(self.name) == fold(other.name) and not one.isdisjoint(two)


class _Saved(NamedTuple):
    waiting: list[Suggestion]
    refused: list[Suggestion]
    last: tuple[float, str]  # what the last answer did, and when


_NOTHING = _Saved([], [], (0.0, ""))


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
        if any(map(new.is_like, saved.refused)):
            raise ValueError("the user has said no to this. Don't ask again")
        if any((name, heard) == (other.name, other.heard) and new.is_like(other) for other in saved.waiting):
            return
        if any(map(new.is_like, saved.waiting)):
            raise ValueError("almost the same already waits for the user's answer")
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
        done = _carry_out(asked) if yes else _ALREADY if _is_in_use(asked) else _UNCHANGED
        refused = [*saved.refused, *([] if yes else [asked._replace(at=time.time())])]
        _save(_Saved([other for other in saved.waiting if other is not asked], refused, (time.time(), done)))


def go_on() -> None:
    """The user has seen what the last answer did."""
    with _lock():
        _save(_load()._replace(last=(0.0, "")))


def tidy() -> None:
    """Delete what is too old from the file as well, and Natterpad's own questions once they aren't wanted."""
    path = suggestions_file()
    if not path.is_file() or path.read_text(encoding="utf-8") == _as_text(_wanted(_load())):
        return
    with _lock():
        _save(_wanted(_load()))


def _wanted(saved: _Saved) -> _Saved:
    return saved if settings.is_on("learn") else saved._replace(
        waiting=[one for one in saved.waiting if not one.is_own])


def _carry_out(asked: Suggestion) -> str:
    if asked.forget:
        names.remove(asked.name)
        return f"{asked.name} is no longer corrected."
    names.add(asked.name, [asked.heard] if asked.heard else [])
    if asked.is_own:
        return f"From your next phrase, “{asked.name}” is typed when you say it."
    if asked.heard:
        return f"From your next phrase, “{asked.heard}” is typed as {asked.name}."
    return f"From your next phrase, the name is written as {asked.name}."


def _is_in_use(asked: Suggestion) -> bool:
    try:
        if asked.forget:
            return names.find(names.read(), asked.name) is None
        before, after = names.plan(asked.name, [asked.heard] if asked.heard else [])
        return before == after
    except (OSError, ValueError):
        return False


def _load() -> _Saved:
    """Without what is too old. Nothing if it is damaged, so that nothing is asked or answered either.

    Another program could write anything here. That must not stop the app, or show something else than a yes saves.
    """
    try:
        path = suggestions_file()
        if not path.is_file() or path.stat().st_size > _LONGEST_FILE:
            return _NOTHING
        data = json.loads(path.read_text(encoding="utf-8"))
        at, done = data["last"]
        return _Saved(_recent(data["waiting"]), _recent(data["refused"], refused=True),
                      (at, done) if 0 <= time.time() - at < _SHOWN and _can_be_shown(done) else _NOTHING.last)
    except (OSError, ValueError, TypeError, LookupError, ArithmeticError, RecursionError):
        return _NOTHING


def _recent(rows: list, refused: bool = False) -> list[Suggestion]:
    """A no to one of Natterpad's own questions counts for ever."""
    found = [Suggestion(id, float(at), bool(forget), name, heard) for id, at, forget, name, heard in rows]
    return [one for one in found if one.name and (0 <= time.time() - one.at < _KEPT or refused and one.is_own)
            and all(map(_can_be_shown, (one.id, one.name, one.heard))) and (one.forget or _is_allowed(one))]


def _is_allowed(one: Suggestion) -> bool:
    """By the rules for agents, which another program that writes to the file could go around. Names that the user has
    listed don't have to follow them, such as C#."""
    if one.is_own:
        return len(one.name) <= _LONGEST_SAYING
    try:
        return ((one.name in names.load_names() or check_name(one.name) == one.name)
                and (not one.heard or check_heard(one.heard) == one.heard))
    except ValueError:
        return False


def _can_be_shown(text: object) -> bool:
    return (isinstance(text, str) and len(text) <= _LONGEST_TEXT and text.isprintable()
            and not any(unicodedata.bidirectional(char) in ("R", "AL", "AN") for char in text))


def _save(saved: _Saved) -> None:
    replace_file(suggestions_file(), _as_text(saved))


def _as_text(saved: _Saved) -> str:
    return json.dumps(saved._replace(refused=saved.refused[-_MOST_REFUSED:])._asdict())


def _lock() -> FileLock:
    path = suggestions_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    return FileLock(path.with_suffix(".lock"), timeout=_LOCK_SECONDS)
