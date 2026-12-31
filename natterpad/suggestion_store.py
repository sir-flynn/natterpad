"""Keeps the questions of one kind that wait for the user, what they said no to, and what their last answer did.

An agent can only add a question here, and can't answer, change or withdraw one. Each kind has a file of its own, as an
AI app can keep an older `natterpad mcp` running, which would lose what it doesn't know.
"""
import json
import time
import unicodedata
from abc import ABC, abstractmethod
from pathlib import Path
from typing import NamedTuple, Protocol, Self

from . import settings
from .files import replace_file
from .user_files import lock

MOST_WAITING = 5
KEPT = 24 * 3600.0  # seconds that a question waits, and that a no to an agent counts for
SHOWN = 60.0  # seconds that the window can still say what the last answer did
MOST_REFUSED = 300  # that are remembered, the newest
_UNCHANGED = "Nothing was changed."
_ALREADY = "This change was already made, and it stays."  # by the user, or by a yes after which the disk was full
LONGEST_FILE, _LONGEST_TEXT = 256 * 1024, 400  # characters; what Natterpad writes is far shorter


class Asked(Protocol):
    """A named tuple that begins with these two."""
    id: str
    at: float

    @property
    def is_own(self) -> bool:
        """Asked by Natterpad itself. A no to it counts for ever."""

    def is_like(self, other: Self) -> bool:
        """Whether a no to one is a no to the other."""


class _Saved[Kind: Asked](NamedTuple):
    waiting: list[Kind]
    refused: list[Kind]
    last: tuple[float, str]  # what the last answer did, and when


_NOTHING = _Saved([], [], (0.0, ""))


class SuggestionStore[Kind: Asked](ABC):
    def __init__(self, name: str, kind: type[Kind]) -> None:
        self._name = name
        self.kind = kind

    @abstractmethod
    def _carry_out(self, asked: Kind) -> str:
        """Returns what a yes did. Raises ValueError or OSError if it can't be done."""

    @abstractmethod
    def _is_in_use(self, asked: Kind) -> bool:
        ...

    @abstractmethod
    def _is_allowed(self, asked: Kind) -> bool:
        """By the rules for agents too, which another program that writes to the file could go around."""

    def file(self) -> Path:
        return settings.config_dir() / self._name

    def waiting(self) -> list[Kind]:
        """The oldest first."""
        return self._load().waiting

    def last_answer(self) -> str:
        """What it did, until the user has seen it. A second click in the same place can so not answer the next
        question."""
        return self._load().last[1]

    def add(self, new: Kind) -> None:
        """Raises ValueError if the user can't be asked this now."""
        with lock(self.file()):
            saved = self._load(to_change=True)
            if any(map(new.is_like, saved.refused)):
                raise ValueError("the user has said no to this. Don't ask again")
            if any(other[2:] == new[2:] for other in saved.waiting):
                return
            if any(map(new.is_like, saved.waiting)):
                raise ValueError("almost the same already waits for the user's answer")
            if len(saved.waiting) >= MOST_WAITING:
                raise ValueError(f"{MOST_WAITING} suggestions already wait for the user's answer")
            self._save(saved._replace(waiting=[*saved.waiting, new]))

    def answer(self, number: str, yes: bool) -> None:
        """Does nothing if this question is no longer open. Raises ValueError or OSError if a yes can't be carried
        out."""
        with lock(self.file()):
            saved = self._load(to_change=True)
            asked = next((other for other in saved.waiting if other.id == number), None)
            if not asked:
                return
            done = self._carry_out(asked) if yes else _ALREADY if self._is_in_use(asked) else _UNCHANGED
            refused = [*saved.refused, *([] if yes else [asked._replace(at=time.time())])]
            self._save(_Saved([other for other in saved.waiting if other is not asked], refused, (time.time(), done)))

    def go_on(self) -> None:
        """The user has seen what the last answer did."""
        with lock(self.file()):
            saved = self._load(to_change=True)
            if saved.last[1]:
                self._save(saved._replace(last=_NOTHING.last))

    def _load(self, to_change: bool = False) -> _Saved[Kind]:
        """Without what is too old. Nothing if it is damaged, so that nothing is asked or answered either.
        Raises OSError if it can't be read now and is to be changed, as what is in it would be lost.

        Another program could write anything here. That must not stop the app, or show something else than a yes saves.
        """
        try:
            path = self.file()
            if not path.is_file() or path.stat().st_size > LONGEST_FILE:
                return _NOTHING
            data = json.loads(path.read_text(encoding="utf-8"))
            at, done = data["last"]
            return _Saved(self._recent(data["waiting"]), self._recent(data["refused"], refused=True),
                          (at, done) if 0 <= time.time() - at < SHOWN and can_be_shown(done) else _NOTHING.last)
        except OSError:
            if to_change:
                raise
            return _NOTHING
        except (ValueError, TypeError, LookupError, ArithmeticError, RecursionError):
            return _NOTHING

    def _recent(self, rows: list, refused: bool = False) -> list[Kind]:
        found = [self.kind(id, float(at), *rest) for id, at, *rest in rows]
        return [one for one in found if (0 <= time.time() - one.at < KEPT or refused and one.is_own)
                and can_be_shown(one.id) and self._is_allowed(one)]

    def _save(self, saved: _Saved[Kind]) -> None:
        kept = saved._replace(refused=saved.refused[-MOST_REFUSED:])
        replace_file(self.file(), json.dumps(kept._asdict()))


def can_be_shown(text: object) -> bool:
    return (isinstance(text, str) and len(text) <= _LONGEST_TEXT and text.isprintable()
            and not any(unicodedata.bidirectional(char) in ("R", "AL", "AN") for char in text))
