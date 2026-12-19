"""The push-to-talk session: what has been typed, and what may still be edited."""
import logging
import os
import queue
import threading
import time
from collections.abc import Callable
from typing import Protocol

from .cleanup import append_words, drop_last_word
from .cuts import add_cut, remove_cuts
from .recording import Recording

log = logging.getLogger(__name__)


class Typer(Protocol):
    """Types into the focused window. Each platform has its own."""

    def typeable(self, text: str) -> str:
        """The characters that will actually be sent. One Backspace deletes each of them."""

    def type(self, text: str) -> None: ...

    def backspace(self, count: int) -> None: ...

    def delete_word(self) -> None: ...


class Dictation:
    """Hold-to-talk session. Words appear while F13 is held. F14 removes one word."""

    def __init__(self, jobs: queue.Queue, typer: Typer,
                 start_recording: Callable[[], Recording | None],
                 focused_window: Callable[[], str | None], stale_seconds: float) -> None:
        self._jobs = jobs
        self._typer = typer
        self._start_recording = start_recording
        self._focused_window = focused_window
        self._stale_seconds = stale_seconds  # later than this after release, text is not typed
        self._lock = threading.Lock()
        self._rec: Recording | None = None
        self._live: list[Recording] = []
        self._screen = ""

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
        rec.window = self._focused_window()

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
            remaining, removed = drop_last_word(self._screen)
            self._screen = remaining
            if removed:
                for rec in self._live:
                    if rec.screen.endswith(removed):
                        rec.screen = rec.screen[:-len(removed)]
                        rec.cuts = add_cut(rec.cuts, len(rec.screen.split()), removed.strip())
                        break

    def disturb(self, window: str | None = None) -> None:
        """A key or click reached the window, so typed text can no longer be edited safely."""
        with self._lock:
            for rec in self._live:
                if window is None or not rec.window or window == rec.window:
                    rec.disturbed = True

    @property
    def busy(self) -> bool:
        """True from the key press until the phrase has settled."""
        with self._lock:
            return bool(self._live)

    def type_owned(self, rec: Recording, text: str) -> bool:
        """Add newly heard words to this utterance."""
        with self._lock:
            target = self._typer.typeable(append_words(rec.screen, text))
            if not target.startswith(rec.screen) and not self._can_delete(rec):
                target = self._typer.typeable(f"{rec.screen} {text}")
            return self._edit(rec, target)

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Turn this utterance into the full-phrase review, then leave one trailing space."""
        with self._lock:
            shown = self._typer.typeable(reviewed).strip()
            shown = remove_cuts(shown, rec.screen, rec.cuts) if shown else rec.screen.strip()
            rec.cuts = []
            target = shown + " " if shown else ""
            if rec.disturbed or not (target.startswith(rec.screen) or self._same_window(rec)):
                log.info("keeping the live text; the cursor or window may have changed")
                return False
            if self.stale(rec):
                log.warning("review finished too late; keeping the live text")
                target = rec.screen.rstrip() + " " if rec.screen else ""
            return self._edit(rec, target)

    def _can_delete(self, rec: Recording) -> bool:
        """False when Backspace could land somewhere other than this utterance."""
        return not rec.disturbed and not self.stale(rec) and self._same_window(rec)

    def stale(self, rec: Recording) -> bool:
        return bool(rec.released_at) and time.monotonic() - rec.released_at > self._stale_seconds

    def _same_window(self, rec: Recording) -> bool:
        return rec.window is None or self._focused_window() in {None, rec.window}

    def _edit(self, rec: Recording, target: str) -> bool:
        """Retype only what differs after the shared start. The caller holds the lock."""
        old = rec.screen
        if not self._screen.endswith(old):
            return False
        keep = len(os.path.commonprefix([old, target]))
        self._typer.backspace(len(old) - keep)
        self._typer.type(target[keep:])
        self._screen = self._screen[:len(self._screen) - len(old)] + target
        rec.screen = target
        return True

    def finish_job(self, rec: Recording) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)

    def revert(self, rec: Recording) -> None:
        with self._lock:
            if rec.screen and self._can_delete(rec):
                self._edit(rec, "")
