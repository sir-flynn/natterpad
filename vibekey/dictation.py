"""The push-to-talk session: the text each phrase should show, and what is on screen so far."""
import logging
import os
import queue
import re
import threading
import time
from collections.abc import Callable
from typing import Protocol

from .cleanup import append_words, drop_last_word
from .config import RESUME_DELAY, RESUME_POLL, RESUME_SECONDS
from .cuts import add_cut, remove_cuts
from .edits import Edit, find_edits, worth_moving_for
from .recording import Recording

log = logging.getLogger(__name__)

_CHUNK = 8  # characters deleted or moved over between checks that the window is still focused
_NEXT_WORD = re.compile(r"\s*\S+|\s+")
_YIELD = 0.002  # lets a waiting keypad key in between words
_OWN_KEYS = 0.1  # the desktop may register our last keystroke this much late


class Typer(Protocol):
    """Types into the focused window."""

    def typeable(self, text: str) -> str:
        """The characters that will actually be sent. One Backspace deletes each of them."""

    def type(self, text: str) -> None: ...

    def backspace(self, count: int) -> None: ...

    def move(self, count: int) -> None:
        """Move the cursor right by this many characters, or left if negative."""

    def delete_word(self) -> None: ...


class Focus(Protocol):
    """What the desktop says about the focused window and the user."""

    def window(self) -> str | None:
        """An identity for the focused window. Empty if none reports focus, None if unknown."""

    def last_activity(self) -> float | None:
        """When any key or mouse was last used, on the time.monotonic() clock. None if unknown."""

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""


class Dictation:
    """Hold-to-talk session. Words appear while F13 is held. F14 removes one word.

    rec.text is what a phrase should show and rec.screen is what has been typed.
    They differ while another window is focused, and _sync brings them together.
    rec.fallback always begins with rec.screen. It replaces rec.text when it is not safe to delete.
    """

    def __init__(self, jobs: queue.Queue, typer: Typer, focus: Focus,
                 start_recording: Callable[[], Recording | None], stale_seconds: float,
                 in_place: bool = True) -> None:
        self._jobs = jobs
        self._typer = typer
        self._focus = focus
        self._start_recording = start_recording
        self._stale_seconds = stale_seconds  # a review finished later than this is not used
        self._in_place = in_place  # move the cursor to each mistake, rather than retype the end
        self._resumed_at = 0.0  # when a phrase last stopped waiting for its window
        self._typing = threading.Lock()  # held while keys are sent
        self._lock = threading.Lock()  # guards the two fields below, and is only held briefly
        self._rec: Recording | None = None
        self._live: list[Recording] = []  # oldest first; the worker is on the first one

    def press(self) -> None:
        with self._lock:
            if self._rec is not None:
                return
        rec = self._start_recording()
        if rec is None:
            return
        with self._lock:
            if self._rec is not None:
                rec.abort()
                return
            self._rec = rec
            self._live.append(rec)
            self._jobs.put(rec)
        threading.Thread(target=self._note_window, args=(rec,), daemon=True).start()

    def _note_window(self, rec: Recording) -> None:
        """Runs off the keypad thread, so a slow lookup cannot delay the key release."""
        rec.window = self._focus.window()

    def release(self) -> None:
        with self._lock:
            rec = self._rec
            self._rec = None
        if rec:
            rec.release()

    def cancel(self) -> None:
        """Delete the previous word in the focused window. One press, one word."""
        with self._typing:
            rec = next(iter(self._phrases()), None)
            if rec and rec.behind and not self._elsewhere(rec):
                self._return_to_end(rec)
            self._typer.delete_word()
            if rec is None or not rec.screen.strip() or self._elsewhere(rec):
                return
            whole = rec.text if rec.text.startswith(rec.screen) else rec.fallback
            pending = whole[len(rec.screen):]
            rec.screen, removed = drop_last_word(rec.screen)
            rec.text = rec.fallback = rec.screen + pending.lstrip()
            rec.cuts = add_cut(rec.cuts, len(rec.screen.split()), removed.strip())
            rec.typed_at = time.monotonic()

    @property
    def busy(self) -> bool:
        """True from the key press until the phrase has been dealt with."""
        with self._lock:
            return bool(self._live)

    def disturb(self, add_space: bool = False) -> None:
        """Another key is about to reach the window, so typed text can no longer be edited safely.

        add_space still ends the phrase with a space, when the cursor can't have moved.
        """
        with self._typing:
            for rec in self._phrases():
                if not self._elsewhere(rec):
                    rec.add_space = add_space and (rec.add_space or not rec.disturbed)
                    rec.disturbed = True

    def add_words(self, rec: Recording, text: str) -> None:
        """Add newly heard words. They are typed now, or when the phrase's window returns."""
        with self._typing:
            rec.text = self._typer.typeable(append_words(rec.text, text))
            if rec.text.startswith(rec.screen):
                rec.fallback = rec.text
            else:
                rec.fallback = self._typer.typeable(f"{rec.fallback.rstrip()} {text}")
        self._sync(rec)

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Turn this phrase into its review, then leave one trailing space."""
        with self._typing:
            live = rec.text.rstrip() + " " if rec.text.strip() else ""
            self._away(rec)  # notes keys used in another window as not being for this phrase
            if rec.disturbed:
                live = live if rec.add_space else rec.text
                rec.text = live
            elif self.stale(rec):
                log.warning("review finished too late; keeping the live text")
                rec.text = live
            elif self._touched(rec):
                log.info("a key or the mouse was used; keeping the live text")
                rec.text = live
            else:
                shown = self._typer.typeable(reviewed).strip()
                shown = remove_cuts(shown, rec.text, rec.cuts) if shown else live.strip()
                rec.text = shown + " " if shown else ""
            rec.fallback = live if live.startswith(rec.screen) else rec.fallback.rstrip() + " "
            rec.cuts = []
        return self._finish(rec)

    def revert(self, rec: Recording) -> None:
        """Take back a phrase that was too short to be speech."""
        with self._typing:
            rec.text, rec.fallback = "", rec.screen
        self._sync(rec)

    def finish_job(self, rec: Recording) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)

    def stale(self, rec: Recording) -> bool:
        """True when too long has passed since the key release, not counting time spent away."""
        since = max(rec.released_at, self._resumed_at)
        return bool(rec.released_at) and time.monotonic() - since > self._stale_seconds

    def _phrases(self) -> list[Recording]:
        with self._lock:
            return list(self._live)

    def _finish(self, rec: Recording) -> bool:
        """Show the whole phrase, waiting for its window if need be. False to give up on it."""
        deadline = time.monotonic() + RESUME_SECONDS
        while not self._sync(rec):
            self._resumed_at = time.monotonic()
            if self._superseded(rec) or time.monotonic() > deadline:
                log.warning("gave up on a phrase whose window was not focused again")
                return False
            time.sleep(RESUME_POLL)
        return True

    def _superseded(self, rec: Recording) -> bool:
        """True once a newer phrase has been started in another window."""
        return any(other.window not in {None, rec.window} for other in self._phrases() if other is not rec)

    def _sync(self, rec: Recording) -> bool:
        """Bring the screen in line with rec.text. False if another window is focused."""
        while True:
            with self._typing:
                if self._away(rec):
                    return False
                if rec.behind or not rec.text.startswith(rec.screen):
                    if self._can_delete(rec):
                        if not self._correct(rec):
                            return False
                    else:
                        log.info("keeping the live text; the cursor may have moved")
                        rec.text, rec.behind = rec.fallback, 0
                if rec.screen == rec.text:
                    return True
                self._type_next_word(rec, rec.text)
            time.sleep(_YIELD)

    def _correct(self, rec: Recording) -> bool:
        """Make the screen match rec.text. False if the window changes part-way.

        The typing lock is held throughout, so a keypad key cannot land in half-corrected text.
        """
        edits = find_edits(rec.screen, rec.text)
        if not self._in_place or not worth_moving_for(edits, rec.screen, rec.text):
            return self._move(rec, 0) and self._retype_end(rec, rec.text)
        if edits[0].end == len(rec.screen):
            last = edits.pop(0)
            if not self._move(rec, 0) or not self._retype_end(rec, rec.screen[:last.start] + last.new):
                return False
        return all(self._edit(rec, edit) for edit in edits) and self._move(rec, 0)

    def _edit(self, rec: Recording, edit: Edit) -> bool:
        """Change one place inside the text. The old words go last, so leaving can't lose any."""
        before, after = rec.screen[:edit.end], rec.screen[edit.end:]
        if not self._move(rec, len(after)) or self._away(rec):
            return False
        if edit.new:
            self._typer.type(edit.new)
            rec.screen = rec.fallback = before + edit.new + after
            rec.typed_at = time.monotonic()
        if edit.end > edit.start:
            if not self._move(rec, len(edit.new + after)) or self._away(rec):
                return False
            self._typer.backspace(edit.end - edit.start)
            rec.screen = rec.fallback = before[:edit.start] + edit.new + after
            rec.retyped += edit.end - edit.start
            rec.typed_at = time.monotonic()
        return True

    def _move(self, rec: Recording, behind: int) -> bool:
        """Put the cursor this many characters before the end. False if the window changes."""
        while rec.behind != behind:
            if self._away(rec):
                return False
            step = max(-_CHUNK, min(_CHUNK, rec.behind - behind))
            self._typer.move(step)
            rec.behind -= step
            rec.typed_at = time.monotonic()
        return True

    def _return_to_end(self, rec: Recording) -> None:
        """After an interrupted correction, unless a click has already moved the cursor."""
        if not self._focus.clicks_move_cursor():
            self._typer.move(rec.behind)
        rec.behind = 0

    def _retype_end(self, rec: Recording, target: str) -> bool:
        """Retype what differs after the shared start. False if the window changes part-way."""
        while not target.startswith(rec.screen):
            if self._away(rec):
                return False
            extra = len(rec.screen) - len(os.path.commonprefix([rec.screen, target]))
            count = min(extra, _CHUNK)
            self._typer.backspace(count)
            rec.screen = rec.screen[:-count]
            rec.retyped += count
            rec.typed_at = time.monotonic()
        rec.fallback = target
        while rec.screen != target:
            if self._away(rec):
                return False
            self._type_next_word(rec, target)
        rec.fallback = rec.screen
        return True

    def _type_next_word(self, rec: Recording, target: str) -> None:
        """Whole words, so that Cancel never finds half of one."""
        added = _NEXT_WORD.match(target, len(rec.screen)).group()
        self._typer.type(added)
        rec.screen += added
        rec.typed_at = time.monotonic()

    def _can_delete(self, rec: Recording) -> bool:
        """False when Backspace could land somewhere other than at the end of this phrase."""
        if rec.disturbed or self._touched(rec):
            return False
        return not rec.away_at or not self._focus.clicks_move_cursor()

    def _touched(self, rec: Recording) -> bool:
        """True if a key or the mouse was used since the last typing or the return to the window."""
        if not rec.typed_at:
            return False
        activity = self._focus.last_activity()
        since = max(rec.typed_at + _OWN_KEYS, rec.away_at + RESUME_DELAY)
        return activity is not None and activity > since

    def _elsewhere(self, rec: Recording) -> bool:
        """True unless this phrase's window, when known, is seen to be focused."""
        return bool(rec.window) and self._focus.window() != rec.window

    def _away(self, rec: Recording) -> bool:
        """Like _elsewhere, and still true for a moment after the window is focused again."""
        if self._elsewhere(rec):
            rec.away_at = time.monotonic()
        return bool(rec.away_at) and time.monotonic() - rec.away_at < RESUME_DELAY
