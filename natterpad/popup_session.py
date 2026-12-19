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
from .popup import FINAL_SECONDS, Popup, View, card, plain, stack
from .recording import Recording

log = logging.getLogger(__name__)

_QUIET = 0.3  # no key or mouse for this long, so no shortcut is being pressed
_LOOKUPS = 4  # tries at finding out which window the phrase is for
_LOOKUP_GAP = 0.1
_PATIENCE = 5.0  # the mouse may never rest, so type after this long all the same

_Finished = tuple[Recording, Callable[[], None]]  # a corrected phrase, and what to call once it is typed


class PopupDictation(Dictation):
    """Nothing reaches the window until the phrase is corrected, so nothing there is ever deleted.

    Corrected phrases are typed from their own thread, so the next one can be heard and shown
    meanwhile. rec.screen stays empty until then. A key pressed meanwhile, such as Enter, only
    means that the phrase lands after whatever that key did.
    """

    def __init__(self, jobs: queue.Queue, typer: Typer, focus: Focus,
                 start_recording: Callable[[], Recording | None], stale_seconds: float, popup: Popup) -> None:
        super().__init__(jobs, typer, focus, start_recording, stale_seconds)
        self._popup = popup
        self._drawing = threading.Lock()  # so that the newest state is always the last one shown
        self._finished: list[_Finished] = []  # oldest first, guarded by self._lock
        self._more = threading.Event()
        threading.Thread(target=self._keep_typing, name="typing", daemon=True).start()

    def press(self) -> None:
        super().press()
        if self.busy:
            self._show()

    def release(self) -> None:
        super().release()
        if self.busy:
            self._show()

    def cancel(self) -> None:
        """Delete the previous word: in the pop-up if there are any, otherwise in the window."""
        with self._typing:
            held = [rec for rec in self._phrases() if rec.text[len(rec.screen):].strip()]
            if held:
                rec = held[-1]
                kept, removed = drop_last_word(rec.text[len(rec.screen):])
                rec.text = rec.fallback = rec.screen + kept
                rec.cuts = add_cut(rec.cuts, len(rec.text.split()), removed.strip())
                rec.card = plain(rec.text)
        if held:
            self._show()
        else:
            super().cancel()

    def add_words(self, rec: Recording, text: str) -> None:
        with self._typing:
            rec.text = rec.fallback = self._typer.typeable(append_words(rec.text, text))
            rec.card = plain(rec.text)
        self._show()

    def settle(self, rec: Recording, reviewed: str, on_typed: Callable[[], None]) -> None:
        """Show the corrected phrase, and leave it to be typed into the window where it was started."""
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
            rec.card = card(mark_changes(live, final))
            rec.ready_at = time.monotonic()
            with self._lock:
                self._live.remove(rec)
                if final:
                    self._finished.append((rec, on_typed))
        self._show()
        self._more.set()

    def finish_job(self, rec: Recording) -> None:
        super().finish_job(rec)
        self._show()

    def wait_until_typed(self, seconds: float) -> None:
        deadline = time.monotonic() + seconds
        while self._finished and time.monotonic() < deadline:
            time.sleep(RESUME_POLL)

    @property
    def busy(self) -> bool:
        return bool(self._phrases())

    def _phrases(self) -> list[Recording]:
        with self._lock:
            return [*(rec for rec, _ in self._finished), *self._live]

    def _show(self, typed: Recording | None = None) -> None:
        """Draw every phrase in the queue, or for a moment the one that has just been typed."""
        with self._drawing:
            if phrases := self._phrases():
                self._popup.show(stack([rec.card for rec in phrases], self._rec is phrases[-1]))
            elif typed:
                self._popup.show(View((typed.card,), seconds=FINAL_SECONDS))
            else:
                self._popup.hide()

    def _note_window(self, rec: Recording) -> None:
        for _ in range(_LOOKUPS):
            super()._note_window(rec)
            if rec.window is not None:  # an empty answer stands, as a later one may be for another window
                return
            time.sleep(_LOOKUP_GAP)

    def _keep_typing(self) -> None:
        while True:
            with self._lock:
                waiting = list(self._finished)
            if not waiting:
                self._more.wait()
                self._more.clear()
            elif not any(self._deliver(phrase, waiting[:index]) for index, phrase in enumerate(waiting)):
                time.sleep(RESUME_POLL)

    def _deliver(self, phrase: _Finished, earlier: list[_Finished]) -> bool:
        """Type this phrase if it is its turn. True once it has been dealt with."""
        rec, on_typed = phrase
        if any(other.window == rec.window for other, _ in earlier):
            rec.ready_at = time.monotonic()
            return False
        typed_before = rec.typed_at
        try:
            typed = not rec.text.strip() or self._sync(rec)  # every word may have been cancelled
            if rec.typed_at != typed_before:
                self._pause_others(rec)
            if not typed and time.monotonic() - max(rec.ready_at, rec.typed_at) < RESUME_SECONDS:
                return False
            if not typed:
                log.warning("gave up on a phrase whose window was not focused again")
        except Exception:
            log.exception("a phrase could not be typed")
            typed = False
        with self._lock:
            self._finished.remove(phrase)
        self._show(rec if typed and rec.screen else None)
        on_typed()
        return True

    def _pause_others(self, typed: Recording) -> None:
        """Nobody watched for their windows meanwhile, so they wait as if theirs had just been focused again."""
        with self._lock:
            for rec, _ in self._finished:
                if rec.window != typed.window:
                    rec.away_at = time.monotonic()

    def _elsewhere(self, rec: Recording) -> bool:
        """A whole phrase is at stake, so a phrase of unknown place is typed only while the focus is unknown too."""
        return self._focus.window() != rec.window

    def _away(self, rec: Recording) -> bool:
        """Also true while the user is at the keyboard, as a held Ctrl would turn letters into shortcuts."""
        return super()._away(rec) or self._in_use(rec)

    def _in_use(self, rec: Recording) -> bool:
        now = time.monotonic()
        if now - max(rec.ready_at, rec.away_at) > _PATIENCE:
            return False
        activity = self._focus.last_activity()
        return activity is not None and now - activity < _QUIET and activity > rec.typed_at + OWN_KEYS
