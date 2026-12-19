"""Dictation that shows its words in the pop-up, and types them once they are final."""
import logging
import queue
import threading
import time
from collections.abc import Callable

from .changes import count_changed, mark_changes
from .cleanup import append_words, drop_last_word
from .config import RESUME_POLL, RESUME_SECONDS
from .cuts import add_cut, remove_cuts
from .dictation import OWN_KEYS, Dictation, Focus, Typer
from .popup import FINAL_SECONDS, Popup, plain, view
from .recording import Recording

log = logging.getLogger(__name__)

_QUIET = 0.3  # no key or mouse for this long, so no shortcut is being pressed
_LOOKUPS = 4  # tries at finding out which window the phrase is for
_LOOKUP_GAP = 0.1
_PATIENCE = 5.0  # the mouse may never rest, so type after this long all the same


class PopupDictation(Dictation):
    """Nothing reaches the window until the phrase is corrected, so nothing there is ever deleted.

    rec.screen stays empty until then. A key pressed meanwhile, such as Enter, only means that
    the phrase lands after whatever that key did.
    """

    def __init__(self, jobs: queue.Queue, typer: Typer, focus: Focus,
                 start_recording: Callable[[], Recording | None], stale_seconds: float, popup: Popup) -> None:
        super().__init__(jobs, typer, focus, start_recording, stale_seconds)
        self._popup = popup
        self._settled_at = 0.0
        self._parked: list[Recording] = []  # waiting for their window while newer ones go on, oldest first

    def press(self) -> None:
        waiting = self.busy  # an earlier phrase is still on show
        super().press()
        if self.busy and not waiting:
            self._popup.show(plain(""))

    def cancel(self) -> None:
        """Delete the previous word: in the pop-up if there are any, otherwise in the window."""
        with self._typing:
            held = [rec for rec in self._phrases() if rec.text[len(rec.screen):].strip()]
            if held:
                rec = held[-1]
                kept, removed = drop_last_word(rec.text[len(rec.screen):])
                rec.text = rec.screen + kept
                rec.fallback = rec.text
                rec.cuts = add_cut(rec.cuts, len(rec.text.split()), removed.strip())
                self._popup.show(plain(rec.text))
                return
        super().cancel()

    def add_words(self, rec: Recording, text: str) -> None:
        with self._typing:
            rec.text = rec.fallback = self._typer.typeable(append_words(rec.text, text))
            self._popup.show(plain(rec.text))

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Show the corrected phrase, then type it into the window where it was started."""
        with self._typing:
            live = rec.text.strip()
            final = live
            if self.stale(rec):
                log.warning("review finished too late; keeping the live text")
            elif shown := self._typer.typeable(reviewed).strip():
                final = remove_cuts(shown, live, rec.cuts)
            rec.cuts = []
            rec.text = rec.fallback = final + " " if final else ""
            rec.retyped = count_changed(live, final)
            if final:
                self._popup.show(view(mark_changes(live, final)))
        self._settled_at = time.monotonic()
        done = self._finish(rec)
        if done and rec.screen:
            self._popup.show(view(mark_changes(live, rec.screen.strip()), FINAL_SECONDS))
        return done

    def _note_window(self, rec: Recording) -> None:
        for _ in range(_LOOKUPS):
            super()._note_window(rec)
            if rec.window is not None:  # an empty answer stands, as a later one may be for another window
                return
            time.sleep(_LOOKUP_GAP)

    def _elsewhere(self, rec: Recording) -> bool:
        """A whole phrase is at stake, so going from an app that reports no focus to one that does counts too."""
        return self._focus.window() != "" if rec.window == "" else super()._elsewhere(rec)

    def _finish(self, rec: Recording) -> bool:
        """Nothing of this phrase may be in its window yet, so a newer phrase elsewhere must not drop it."""
        if super()._finish(rec):
            return True
        if self._superseded(rec):
            with self._lock:
                self._parked.append(rec)
            threading.Thread(target=self._deliver, args=(rec,), name="parked-phrase", daemon=True).start()
        return False

    def _deliver(self, rec: Recording) -> None:
        deadline = time.monotonic() + RESUME_SECONDS
        while not (done := self._sync(rec)) and time.monotonic() < deadline:
            time.sleep(RESUME_POLL)
        with self._lock:
            self._parked.remove(rec)
        if not done:
            log.warning("gave up on a phrase whose window was not focused again")
        elif not self.busy:
            self._popup.show(plain(rec.screen.strip(), FINAL_SECONDS))

    def _away(self, rec: Recording) -> bool:
        """Also true while the user is at the keyboard, as a held Ctrl would turn letters into shortcuts."""
        return super()._away(rec) or self._behind_another(rec) or self._in_use(rec)

    def _behind_another(self, rec: Recording) -> bool:
        """True while an earlier phrase is still to be typed into the window in use."""
        with self._lock:
            parked = list(self._parked)
        earlier = parked[:parked.index(rec)] if rec in parked else parked
        return bool(earlier) and self._focus.window() in {other.window for other in earlier}

    def _in_use(self, rec: Recording) -> bool:
        now = time.monotonic()
        if now - max(self._settled_at, rec.away_at) > _PATIENCE:
            return False
        activity = self._focus.last_activity()
        return activity is not None and now - activity < _QUIET and activity > rec.typed_at + OWN_KEYS

    def finish_job(self, rec: Recording) -> None:
        super().finish_job(rec)
        if self.busy:
            self._popup.show(plain(""))  # the next phrase is already being heard
        elif not rec.screen or rec.screen != rec.text:
            self._popup.hide()  # too short, all cancelled, or given up on
