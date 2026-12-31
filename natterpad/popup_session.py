"""Dictation that shows its words in the pop-up, and types them once they are final."""
import logging
import queue
import threading
import time
from collections.abc import Callable

from .changes import count_changed, mark_changes
from .cleanup import append_words, drop_last_word
from .clock_times import write_times
from .config import RESUME_POLL, RESUME_SECONDS
from .consent import shorten
from .cuts import add_cut, remove_cuts
from .dictation import OWN_KEYS, Dictation, Focus, Typer
from .message_ending import MessageEnding
from .other_input import OtherInput, Untold
from .popup import Card, Piece, Popup, card, fade, loudness, plain, stack
from .recording import Recording
from .styles import load
from .trail import Move, Trail, reopen, without_stop

log = logging.getLogger(__name__)

_QUIET = 0.3  # no key or mouse for this long, so no shortcut is being pressed
_LEVEL_SECONDS = 0.1  # between looks at how loud the voice is
_LOOKUPS = 4  # tries at finding out which window the phrase is for
_LOOKUP_GAP = 0.1
_CHANGING = 1.0  # while the user changes app, none of them may report a window for about this long
_JUST_USED = 2.0  # nobody changes app without a key or the mouse, shortly before
_PROMPT = 0.5  # hardly anybody presses the key and then changes window sooner than this
_UNPLACED: Card = (Piece(" [Can't tell which window this is for]"),)
_WAITING: Card = (Piece(" [Waiting for the window where you pressed the key]"),)
_FAINT = 0.7  # as it is not something that was said
_ENTER: Card = (Piece(" [Enter]"),)  # shown after a phrase that Confirm was pressed for
_TELL_AFTER = 1.0  # waiting for less than this needs no explanation
_REMEMBER = 120.0  # how long the end of what was typed may still be carried on
_SAME_EMAIL = 120.0  # a sign-off said this soon belongs to what was typed last in its window
_PATIENCE = 5.0  # the mouse may never rest, so type after this long all the same

_Finished = tuple[Recording, Callable[[], None]]  # a corrected phrase, and what to call once it is typed


def _shown(rec: Recording) -> Card:
    if rec.unplaced:
        return rec.card + _UNPLACED
    if rec.other_microphone and not rec.card and not rec.released:
        return (Piece(f"Listening: {shorten(rec.other_microphone)}", shown=_FAINT),)
    words = fade(rec.card, len(rec.text[len(rec.screen):].split())) if rec.screen else rec.card
    if words and rec.confirm and not rec.cut_off:
        words += _ENTER
    if words and rec.waiting:
        words += _WAITING if rec.window else _UNPLACED
    return words


def _why_waiting(pressed_in: str | None, now: str | None) -> str | None:
    """None if this is where the key was pressed. For the log, so it names no app or window."""
    if pressed_in == now:
        return None
    if pressed_in is None:
        return "it is not known where the key was pressed"
    if now is None:
        return "the window in use could not be looked up"
    if not pressed_in:
        return "no app reported a window when the key was pressed"
    if not now:
        return "no app reports a window now"
    app, separator, _ = pressed_in.partition(":")  # Windows gives only a number for the window
    return f"another window{' of the same app' if separator and now.startswith(f'{app}:') else ''} is in use"


class PopupDictation(Dictation):
    """Nothing reaches the window until the phrase is corrected, so no words there are ever deleted.
    Only the ending of a message that the user's writing style added is, when the next phrase carries it on.

    Corrected phrases are typed from their own thread, so the next one can be heard and shown
    meanwhile. rec.screen stays empty until then. Another key pressed meanwhile only means
    that the phrase lands after whatever that key did.
    """

    def __init__(self, jobs: queue.Queue, typer: Typer, focus: Focus,
                 start_recording: Callable[[], Recording | None], stale_seconds: float, popup: Popup,
                 other_input: OtherInput = Untold()) -> None:
        super().__init__(jobs, typer, focus, start_recording, stale_seconds)
        self._popup = popup
        self._drawing = threading.Lock()  # so that the newest state is always the last one shown
        self._finished: list[_Finished] = []  # oldest first, guarded by self._lock
        self._more = threading.Event()
        self._trail = Trail()
        self._other_input = other_input
        self._ending = MessageEnding(typer, focus, self._trail, other_input)
        self._typed_in: str | None = None  # the window of the last phrase
        self._has_style = False  # the app or website that it is in
        threading.Thread(target=self._keep_typing, name="typing", daemon=True).start()

    def press(self) -> None:
        before = self._rec
        super().press()
        if self.busy:
            self._show()
        if (rec := self._rec) and rec is not before:
            threading.Thread(target=self._follow_voice, args=(rec,), daemon=True).start()

    def _follow_voice(self, rec: Recording) -> None:
        while not rec.released:
            self._popup.hear(loudness(rec.newest(_LEVEL_SECONDS)))
            rec.wait(_LEVEL_SECONDS)
        if self._rec in (None, rec):  # otherwise the next phrase has begun
            self._popup.hear(0)

    def release(self) -> None:
        super().release()
        if self.busy:
            self._show()

    def cancel(self) -> None:
        """Delete the previous word: in the pop-up if there are any, otherwise in the window."""
        with self._typing:
            self._take_back_confirm()
            held = [rec for rec in self._phrases() if rec.text[len(rec.screen):].strip()]
            if held:
                rec = held[-1]
                kept, removed = drop_last_word(rec.text[len(rec.screen):])
                rec.text = rec.fallback = rec.screen + kept
                rec.cuts = add_cut(rec.cuts, len(rec.text.split()), removed.strip())
                rec.card = plain(rec.text)
                rec.confirm = False
            else:
                self._delete_word()
        if self.busy:
            self._show()

    def _delete_word(self) -> None:
        known = self._knows_place()
        super()._delete_word()
        if known:
            self._trail.drop_word(time.monotonic())
            self._watch_others()
        else:
            self._trail.forget()

    def _knows_place(self) -> bool:
        """True while the cursor is still where the trail says."""
        return bool(self._trail.window) and self._trail.holds(self._focus.window(), self._focus.last_activity(),
                                                              OWN_KEYS)

    def disturb(self, add_space: bool = False, send: Callable[[], None] | None = None,
                move: Move | None = None) -> None:
        def send_and_follow() -> None:
            known = move not in (None, Move.LETTER) and self._knows_place()
            if not known:
                self._trail.forget()
            if send:
                send()
            if known:
                self._trail.follow(move, time.monotonic())
                self._watch_others()
            if move in (Move.LEFT, Move.RIGHT, Move.LETTER) and not self._trail.window:
                self._ending.stray()

        super().disturb(add_space, send_and_follow)

    def _watch_others(self) -> None:
        """From our own last key, so that the next phrase can be started with a key on the keyboard. Only where the user
        has a writing style, as it takes a little power."""
        if self._has_style and self._trail.window and load():
            self._other_input.watch(_REMEMBER)

    def confirm(self) -> bool:
        held = super().confirm()
        if held:
            self._show()
        return held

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
            else:
                final = write_times(live)
            rec.cuts = []
            rec.text = rec.fallback = final + " " if final else ""
            rec.retyped = count_changed(live, final)
            rec.card = card(mark_changes(live, final))
            rec.ready_at = time.monotonic()
            rec.expires_at = rec.ready_at + RESUME_SECONDS
            with self._lock:
                self._live.remove(rec)
                if final or rec.confirm:
                    self._finished.append((rec, on_typed))
        self._show()
        self._more.set()

    def revert(self, rec: Recording) -> None:
        with self._typing:
            rec.text = ""
        self.settle(rec, "", lambda: None)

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

    def show_again(self) -> bool:
        self._show()
        return True

    def _show(self) -> None:
        """Draw every phrase in the queue."""
        with self._drawing:
            if phrases := self._phrases():
                self._popup.show(stack([_shown(rec) for rec in phrases], self._rec is phrases[-1]))
            else:
                self._popup.hide()

    def _note_window(self, rec: Recording) -> None:
        rec.window = self._find_window()
        if rec.window is None and self._focus.window() is not None:
            rec.unplaced = True
            if rec in self._phrases():
                self._show()
        self._ending.wake(rec)

    def _find_window(self) -> str | None:
        """The window in use when the key was pressed, or None if that can't be told."""
        pressed = time.monotonic()
        for attempt in range(_LOOKUPS):
            window = self._focus.window()
            if window is not None:
                if self._may_have_moved(pressed, retried=attempt > 0):
                    return None
                return window or self._look_again(pressed)
            time.sleep(_LOOKUP_GAP)
        return None

    def _look_again(self, pressed: float) -> str:
        """The window that is reported a moment after none was, if the user was just changing app.

        Otherwise empty, as it may be one that opened by itself, or that the user went to after pressing the key.
        """
        activity = self._focus.last_activity()
        if activity is None or activity < pressed - _JUST_USED:
            return ""
        while time.monotonic() < pressed + _CHANGING:
            time.sleep(_LOOKUP_GAP)
            window = self._focus.window()
            activity = self._focus.last_activity()
            if activity is None or activity > max(pressed, self._typed_at + OWN_KEYS):
                return ""
            if window:
                return window
        return ""

    def _may_have_moved(self, pressed: float, retried: bool) -> bool:
        """True if a slow answer may be about a window that the user went to after pressing the key."""
        if not retried and time.monotonic() - pressed < _PROMPT:
            return False
        activity = self._focus.last_activity()
        if activity is None:
            return retried
        return activity > max(pressed, self._typed_at + OWN_KEYS)  # our own typing counts as activity too

    def _keep_typing(self) -> None:
        while True:
            with self._lock:
                waiting = list(self._finished)
            if not waiting:
                self._more.wait(_REMEMBER)
                self._more.clear()
                self._forget_old()
            elif not any(self._deliver(phrase, waiting[:index]) for index, phrase in enumerate(waiting)):
                time.sleep(RESUME_POLL)

    def _forget_old(self) -> None:
        with self._typing:
            if time.monotonic() - self._trail.at > _REMEMBER:
                self._trail.forget()

    def _deliver(self, phrase: _Finished, earlier: list[_Finished]) -> bool:
        """Type this phrase if it is its turn. True once it has been dealt with."""
        rec, on_typed = phrase
        if any(other.window == rec.window for other, _ in earlier):
            rec.ready_at = time.monotonic()
            return False
        typed_before = rec.typed_at
        try:
            with self._typing:
                if not rec.text.strip():
                    rec.text = rec.screen  # every word was cancelled, so leave no space either
            typed = self._sync(rec, last=True)
            if rec.typed_at != typed_before:
                self._note_typed(rec)
                self._watch_others()
            if not typed and time.monotonic() < rec.expires_at:
                self._explain_wait(rec)
                return False
            if typed and rec.started_at:
                # Whole seconds, so that this doesn't give away how long a short phrase was.
                log.info("a phrase was typed in %.0fs, after waiting %.0fs",
                         rec.typed_at - rec.started_at, rec.started_at - rec.ready_at)
            if not typed:
                log.warning("gave up on a phrase whose window was not focused again")
        except Exception:
            log.exception("a phrase could not be typed")
            typed = False
        with self._lock:
            self._finished.remove(phrase)
        self._show()
        on_typed()
        return True

    def _explain_wait(self, rec: Recording) -> None:
        """Say in the pop-up and the log why a phrase is not typed, once that has lasted for a moment."""
        why = _why_waiting(rec.window, self._focus.window())
        if why != rec.wait_reason:
            rec.wait_reason, rec.wait_began = why, time.monotonic()
        if why == rec.waiting or (why and time.monotonic() - rec.wait_began <= _TELL_AFTER):
            return
        rec.waiting = why
        if why:
            log.info("a phrase is waiting, as %s", why)
        self._show()

    def _type_next_word(self, rec: Recording) -> bool:
        rec.started_at = rec.started_at or time.monotonic()
        activity = self._check_trail(rec)
        if self._ending.look(rec):
            if self._away(rec):  # the user did something meanwhile, so look again once they have finished
                return False
            activity = self._check_trail(rec)
        if not rec.screen:
            if self._ending.take_back(rec):
                rec.typed_at = self._typed_at = time.monotonic()
                self._ending.look(rec, again=True)
                if self._away(rec):
                    return False
                activity = self._check_trail(rec)
            self._fit_in(rec)
        self._ending.add(rec)
        before = len(rec.screen)
        if not super()._type_next_word(rec):
            return False
        self._typed_in, self._has_style = rec.window, rec.style is not None
        if rec.window and activity is not None:  # otherwise it could never be used
            self._trail.add(rec.window, rec.screen[before:], rec.typed_at)
            self._ending.note(rec)
        self._show()
        return True

    def _check_trail(self, rec: Recording) -> float | None:
        """Forget what was typed before if the cursor may have moved since. Returns when the user was last active."""
        activity = self._focus.last_activity()
        if not (self._trail.holds(rec.window, activity, OWN_KEYS) or rec.by_keyboard
                and self._trail.holds(rec.window, self._other_input.last_used(), OWN_KEYS)):
            self._trail.forget()
        return activity

    def _next_word(self, rec: Recording) -> str:
        """With all that follows if it has the ending of a message."""
        return rec.text[len(rec.screen):] if rec.plain else super()._next_word(rec)

    def _sent(self) -> None:
        """The next phrase begins a new message."""
        self._trail.forget()

    def _fit_in(self, rec: Recording) -> None:
        """Make the phrase part of the sentence that the cursor is in, if that is known."""
        if not self._trail.in_the_middle:
            follows = self._typed_in == rec.window and time.monotonic() - self._typed_at < _SAME_EMAIL
            rec.text = self._lay_out_email(rec, rec.text, self._trail.empty, follows)
        if rec.text.startswith("\n"):
            rec.fallback = rec.text
            return
        if rec.opening and self._trail.unfinished:
            rec.text = reopen(rec.text, rec.opening)
            rec.card = (rec.card[0]._replace(text=reopen(rec.card[0].text, rec.opening)), *rec.card[1:])
        if self._trail.goes_on and rec.card:
            rec.text = without_stop(rec.text)
            rec.card = (*rec.card[:-1], rec.card[-1]._replace(text=without_stop(rec.card[-1].text)))
        if self._trail.has_space:
            rec.text = rec.text.rstrip()
        rec.fallback = rec.text
        if self._trail.needs_space:
            self._typer.type(" ")
            self._typed_at = time.monotonic()
            self._trail.add(rec.window, " ", self._typed_at)

    def _note_typed(self, typed: Recording) -> None:
        """Phrases for this window may wait longer, as it was just in use. Nobody watched for the windows
        of the others meanwhile, so they wait as if theirs had just been focused again."""
        now = time.monotonic()
        with self._lock:
            for rec, _ in self._finished:
                if rec.window == typed.window:
                    rec.expires_at = now + RESUME_SECONDS
                else:
                    rec.away_at = now

    def _may_be_for(self, rec: Recording, window: str) -> bool:
        still_looking = rec.window is None and not rec.unplaced
        return still_looking or rec.window == window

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
