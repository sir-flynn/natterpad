"""The push-to-talk session: the text each phrase should show, and what is on screen so far."""
import logging
import os
import queue
import threading
import time
from collections.abc import Callable
from typing import Protocol

from .cleanup import append_words, drop_last_word
from .config import RESUME_DELAY, RESUME_POLL, RESUME_SECONDS
from .cuts import add_cut, remove_cuts
from .recording import Recording

log = logging.getLogger(__name__)

_CHUNK = 8  # characters sent between checks that the window is still focused
_OWN_KEYS = 0.1  # the desktop may register our last keystroke this much late


class Typer(Protocol):
    """Types into the focused window."""

    def typeable(self, text: str) -> str:
        """The characters that will actually be sent. One Backspace deletes each of them."""

    def type(self, text: str) -> None: ...

    def backspace(self, count: int) -> None: ...

    def delete_word(self) -> None: ...


class Focus(Protocol):
    """What the desktop says about the focused window and the user."""

    def window(self) -> str | None:
        """An identity for the focused window. Empty if none reports focus, None if unknown."""

    def last_activity(self) -> float | None:
        """When any key or mouse was last used, on the time.monotonic() clock. None if unknown."""


class Dictation:
    """Hold-to-talk session. Words appear while F13 is held. F14 removes one word.

    rec.text is what a phrase should show and rec.screen is what has been typed.
    They differ while another window is focused, and _sync brings them together.
    """

    def __init__(self, jobs: queue.Queue, typer: Typer, focus: Focus,
                 start_recording: Callable[[], Recording | None], stale_seconds: float) -> None:
        self._jobs = jobs
        self._typer = typer
        self._focus = focus
        self._start_recording = start_recording
        self._stale_seconds = stale_seconds  # a review finished later than this is not used
        self._lock = threading.Lock()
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
        with self._lock:
            self._typer.delete_word()
            rec = self._live[0] if self._live else None
            if rec is None or not rec.screen.strip() or self._elsewhere(rec):
                return
            pending = rec.text[len(rec.screen):] if rec.text.startswith(rec.screen) else ""
            rec.screen, removed = drop_last_word(rec.screen)
            rec.text = rec.screen + pending
            rec.cuts = add_cut(rec.cuts, len(rec.screen.split()), removed.strip())
            rec.typed_at = time.monotonic()

    @property
    def busy(self) -> bool:
        """True from the key press until the phrase has been dealt with."""
        with self._lock:
            return bool(self._live)

    def disturb(self) -> None:
        """Another key is about to reach the window, so typed text can no longer be edited safely."""
        with self._lock:
            for rec in self._live:
                rec.disturbed = rec.disturbed or not self._elsewhere(rec)

    def add_words(self, rec: Recording, text: str) -> None:
        """Add newly heard words. They are typed now, or when the phrase's window returns."""
        with self._lock:
            target = self._typer.typeable(append_words(rec.text, text))
            if not target.startswith(rec.screen) and not self._can_delete(rec):
                target = self._typer.typeable(f"{rec.text} {text}")
            rec.text = target
        self._sync(rec)

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Turn this phrase into its review, then leave one trailing space."""
        with self._lock:
            live = rec.text.rstrip() + " " if rec.text.strip() else ""
            if self.stale(rec):
                log.warning("review finished too late; keeping the live text")
                rec.text = live
            elif not rec.disturbed and self._touched(rec):
                log.info("a key or the mouse was used; keeping the live text")
                rec.text = live
            elif not rec.disturbed:
                shown = self._typer.typeable(reviewed).strip()
                shown = remove_cuts(shown, rec.text, rec.cuts) if shown else live.strip()
                rec.text = shown + " " if shown else ""
            rec.cuts = []
        return self._finish(rec)

    def revert(self, rec: Recording) -> None:
        """Take back a phrase that was too short to be speech."""
        with self._lock:
            rec.text = ""
        self._sync(rec)

    def finish_job(self, rec: Recording) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)

    def stale(self, rec: Recording) -> bool:
        return bool(rec.released_at) and time.monotonic() - rec.released_at > self._stale_seconds

    def _finish(self, rec: Recording) -> bool:
        """Show the whole phrase, waiting for its window if need be. False to give up on it."""
        deadline = time.monotonic() + RESUME_SECONDS
        while not self._sync(rec):
            if self._superseded(rec) or time.monotonic() > deadline:
                log.warning("gave up on a phrase whose window was not focused again")
                return False
            time.sleep(RESUME_POLL)
        return True

    def _superseded(self, rec: Recording) -> bool:
        """True once a newer phrase has been started in another window."""
        with self._lock:
            return any(other.window not in {None, rec.window} for other in self._live if other is not rec)

    def _sync(self, rec: Recording) -> bool:
        """Retype what differs after the shared start. False if another window is focused.

        Works in short steps, so a window change stops it and the keypad is never blocked for long.
        """
        while True:
            with self._lock:
                if self._away(rec):
                    return False
                if rec.screen == rec.text:
                    return True
                keep = len(os.path.commonprefix([rec.screen, rec.text]))
                extra = len(rec.screen) - keep
                if extra and not self._can_delete(rec):
                    log.info("keeping the live text; the cursor may have moved")
                    rec.text = rec.screen
                    return True
                if extra:
                    count = min(extra, _CHUNK)
                    self._typer.backspace(count)
                    rec.screen = rec.screen[:-count]
                else:
                    added = rec.text[keep:keep + _CHUNK]
                    self._typer.type(added)
                    rec.screen += added
                rec.typed_at = time.monotonic()

    def _can_delete(self, rec: Recording) -> bool:
        """False when Backspace could land somewhere other than at the end of this phrase."""
        return not rec.disturbed and not self._touched(rec)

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
