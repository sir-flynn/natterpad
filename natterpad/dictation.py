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
from .clock_times import write_times
from .config import RESUME_DELAY, RESUME_POLL, RESUME_SECONDS
from .cuts import add_cut, remove_cuts
from .email_layout import lay_out
from .recording import Recording
from .settings import is_on
from .trail import Move

log = logging.getLogger(__name__)

_CHUNK = 8  # characters deleted between checks that the window is still focused
_NEXT_WORD = re.compile(r"\n|[^\S\n]*\S+|[^\S\n]+")
_YIELD = 0.002  # lets a waiting keypad key in between words
_ENTER_DELAY = 0.2  # an app that takes fast typing for a paste would make Enter a new line
OWN_KEYS = 0.1  # the desktop may register our last keystroke this much late


class NotResponding(Exception):
    """The program that is typed into has been stuck for too long. It may still show the last words later."""


class Typer(Protocol):
    """Types into the focused window."""

    def typeable(self, text: str) -> str:
        """The characters that will actually be sent. One Backspace deletes each of them."""

    def type(self, text: str) -> int:
        """How many of the characters were typed. Fewer than all if the window changed meanwhile."""

    def backspace(self, count: int) -> None: ...

    def delete_word(self) -> None: ...

    def new_line(self) -> bool:
        """Shift with Enter, as chat apps don't send the text then. False if a held key is in the way."""

    def enter(self) -> bool:
        """False if a held key such as Shift would turn it into something else, so nothing was sent."""


class Focus(Protocol):
    """What the desktop says about the focused window and the user."""

    def window(self) -> str | None:
        """An identity for the focused window. Empty if none reports focus, None if unknown."""

    def in_email(self) -> bool:
        """True if the focused window is known to be for email."""

    def place(self) -> tuple[str, str]:
        """The name of the program in front and the title of its window, which must not be kept or logged.

        Both are empty if unknown, or where writing styles don't work yet.
        """

    def text_box(self) -> str:
        """What the program calls the text box in use, such as "Type a message to Mum". It must not be kept or logged.

        Empty if that can't be told for certain. This is never what is in the box. It has to answer soon,
        as nothing can be typed meanwhile, but the first question may only wake a browser.
        """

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
                 start_recording: Callable[[], Recording | None], stale_seconds: float) -> None:
        self._jobs = jobs
        self._typer = typer
        self._focus = focus
        self._start_recording = start_recording
        self.stale_seconds = stale_seconds  # a review finished later than this is not used
        self._typed_at = 0.0  # when we last pressed a key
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
            self._take_back_confirm()
            self._delete_word()

    def _delete_word(self) -> None:
        """The caller holds the typing lock."""
        self._typer.delete_word()
        rec = next(iter(self._phrases()), None)
        if rec is None or not rec.screen.strip() or self._elsewhere(rec):
            return
        whole = rec.text if rec.text.startswith(rec.screen) else rec.fallback
        pending = whole[len(rec.screen):]
        rec.screen, removed = drop_last_word(rec.screen)
        rec.text = rec.fallback = rec.screen + pending.lstrip()
        rec.cuts = add_cut(rec.cuts, len(rec.screen.split()), removed.strip())
        rec.typed_at = self._typed_at = time.monotonic()

    def _take_back_confirm(self) -> None:
        """The user is still editing, so isn't ready to send anything after all."""
        for rec in self._maybe_here():
            rec.confirm = False

    def holds_enter(self) -> bool:
        """A quick guess at whether confirm() will have to wait. It never waits for typing in progress."""
        return time.monotonic() - self._typed_at < _ENTER_DELAY or any(not rec.complete for rec in self._maybe_here())

    def confirm(self) -> bool:
        """Enter was pressed. True if it was kept for after the phrases that are still on their way to this window.

        It is then dropped if any of them has lost words, as the message would lack them.
        """
        with self._typing:
            here = self._maybe_here()
            for rec in reversed(here):
                if not rec.complete:
                    rec.confirm = not any(other.cut_off for other in here)  # _sync checks the window before sending it
                    return True
        time.sleep(max(0.0, self._typed_at + _ENTER_DELAY - time.monotonic()))
        return False

    @property
    def busy(self) -> bool:
        """True from the key press until the phrase has been dealt with."""
        with self._lock:
            return bool(self._live)

    @property
    def listening(self) -> bool:
        """True while the key is held."""
        return self._rec is not None

    def show_again(self) -> bool:
        """Put back what a notice has replaced. False if nothing was shown, as here words are only typed."""
        return False

    def lose_words(self, rec: Recording) -> None:
        """Some of this phrase is lost, so Enter must send neither the rest nor what follows it in the same window."""
        with self._typing:
            phrases = self._phrases()
            later = phrases[phrases.index(rec) + 1:] if rec in phrases else []
            for other in (rec, *later):
                if other is rec or not rec.window or other.window in {None, "", rec.window}:
                    other.cut_off = True
                    other.confirm = False

    def disturb(self, add_space: bool = False, send: Callable[[], None] | None = None,
                move: Move | None = None) -> None:
        """Another key is about to reach the window, so typed text can no longer be edited safely.

        add_space still ends the phrase with a space, when the cursor can't have moved.
        send presses that key, if it must not be mixed up with keys that are being typed.
        move is what the key does, where that is known. Only the pop-up has a use for it.
        """
        with self._typing:
            for rec in self._phrases():
                if not self._elsewhere(rec):
                    rec.add_space = add_space and (rec.add_space or not rec.disturbed)
                    rec.disturbed = True
            if send:
                send()

    def between_keys(self, send: Callable[[], None], wait: float) -> bool:
        """Call send while nothing is being typed. False if that takes longer than wait seconds."""
        if not self._typing.acquire(timeout=wait):
            return False
        try:
            send()
        finally:
            self._typing.release()
        return True

    def add_words(self, rec: Recording, text: str) -> None:
        """Add newly heard words. They are typed now, or when the phrase's window returns."""
        with self._typing:
            rec.text = self._typer.typeable(append_words(rec.text, text))
            if rec.text.startswith(rec.screen):
                rec.fallback = rec.text
            else:
                rec.fallback = self._typer.typeable(f"{rec.fallback.rstrip()} {text}")
        self._sync(rec)

    def settle(self, rec: Recording, reviewed: str, on_typed: Callable[[], None]) -> None:
        """Turn this phrase into its review, then leave one trailing space. on_typed is called at the end."""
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
                shown = remove_cuts(shown, rec.text, rec.cuts) if shown else write_times(live.strip())
                rec.text = self._lay_out_email(rec, shown + " " if shown else "")
            rec.fallback = live if live.startswith(rec.screen) else rec.fallback.rstrip() + " "
            rec.cuts = []
        self._finish(rec)
        on_typed()

    def _lay_out_email(self, rec: Recording, text: str, at_start: bool = True, follows: bool = False) -> str:
        here = bool(rec.window) and self._focus.window() == rec.window
        return lay_out(text, at_start, follows) if here and is_on("email") and self._focus.in_email() else text

    def revert(self, rec: Recording) -> None:
        """Take back a phrase that was too short to be speech."""
        with self._typing:
            rec.text, rec.fallback = "", rec.screen
        self._finish(rec)

    def finish_job(self, rec: Recording) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)

    def wait_until_typed(self, seconds: float) -> None:
        """Wait for phrases that are typed after settle returns. Here there are none."""

    def stale(self, rec: Recording) -> bool:
        """True when too long has passed since the key release, not counting time spent away."""
        since = max(rec.released_at, self._resumed_at)
        return bool(rec.released_at) and time.monotonic() - since > self.stale_seconds

    def _phrases(self) -> list[Recording]:
        with self._lock:
            return list(self._live)

    def _finish(self, rec: Recording) -> None:
        """Show the whole phrase, waiting for its window if need be."""
        deadline = time.monotonic() + RESUME_SECONDS
        while not self._sync(rec, last=True):
            self._resumed_at = time.monotonic()
            if self._superseded(rec) or time.monotonic() > deadline:
                log.warning("gave up on a phrase whose window was not focused again")
                return
            time.sleep(RESUME_POLL)

    def _superseded(self, rec: Recording) -> bool:
        """True once a newer phrase has been started in another window."""
        return any(other.window not in {None, rec.window} for other in self._phrases() if other is not rec)

    def _sync(self, rec: Recording, last: bool = False) -> bool:
        """Bring the screen in line with rec.text. False if it has to wait, as when another window is focused.

        The last time, Enter follows if the user has pressed Confirm.
        """
        while True:
            pause = _YIELD
            with self._typing:
                if rec.cut_off:
                    rec.confirm = False  # even if it was pressed after the words were lost
                if rec.screen == rec.text and not (last and rec.confirm):
                    rec.complete = last
                    return True  # wherever the user is now
                if self._away(rec):
                    return False
                if not rec.text.startswith(rec.screen):
                    if self._can_delete(rec):
                        if not self._correct(rec):
                            return False
                    else:
                        log.info("keeping the live text; the cursor may have moved")
                        rec.text = rec.fallback
                if rec.screen != rec.text:
                    if not self._type_next_word(rec):
                        return False
                elif last and rec.confirm:
                    pause = self._typed_at + _ENTER_DELAY - time.monotonic()
                    if pause <= 0:
                        if not self._typer.enter():
                            return False
                        rec.confirm = False
                        self._sent()
                        continue
            time.sleep(pause)

    def _sent(self) -> None:
        """Enter was pressed for a phrase. Only the pop-up has a use for it."""

    def _correct(self, rec: Recording) -> bool:
        """Retype what differs after the shared start. False if the window changes part-way.

        The typing lock is held throughout, so a keypad key cannot land in half-corrected text.
        """
        while not rec.text.startswith(rec.screen):
            if self._away(rec):
                return False
            extra = len(rec.screen) - len(os.path.commonprefix([rec.screen, rec.text]))
            count = min(extra, _CHUNK)
            self._typer.backspace(count)
            rec.screen = rec.screen[:-count]
            rec.retyped += count
            rec.typed_at = self._typed_at = time.monotonic()
        while rec.screen != rec.text:
            if self._away(rec):
                return False
            if not self._type_next_word(rec):
                return False
        rec.fallback = rec.screen
        return True

    def _type_next_word(self, rec: Recording) -> bool:
        """Whole words, so that Cancel never finds half of one. False if a new line has to wait."""
        if rec.text.startswith("\n", len(rec.screen)) and not self._focus.in_email():
            # The user has gone to another tab of the same window, where it could do something else.
            rest = " ".join(rec.text[len(rec.screen):].split())
            rec.text = rec.fallback = f"{rec.screen}{'' if rec.screen[-1:].isspace() else ' '}{rest} "
        added = self._next_word(rec)
        if added == "\n":
            if not self._typer.new_line():
                return False
            rec.screen += added
        else:
            rec.screen += added[:self._typer.type(added)]
        rec.typed_at = self._typed_at = time.monotonic()
        return True

    def _next_word(self, rec: Recording) -> str:
        return _NEXT_WORD.match(rec.text, len(rec.screen)).group()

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
        since = max(rec.typed_at + OWN_KEYS, rec.away_at + RESUME_DELAY)
        return activity is not None and activity > since

    def _maybe_here(self) -> list[Recording]:
        """Phrases for the focused window, and all of them while that isn't known."""
        if not (phrases := self._phrases()):
            return []
        window = self._focus.window()
        return [rec for rec in phrases if window is None or self._may_be_for(rec, window)]

    def _may_be_for(self, rec: Recording, window: str) -> bool:
        return not rec.window or rec.window == window

    def _elsewhere(self, rec: Recording) -> bool:
        """True unless this phrase's window, when known, is seen to be focused."""
        return bool(rec.window) and self._focus.window() != rec.window

    def _away(self, rec: Recording) -> bool:
        """Like _elsewhere, and still true for a moment after the window is focused again."""
        if self._elsewhere(rec):
            rec.away_at = time.monotonic()
        return bool(rec.away_at) and time.monotonic() - rec.away_at < RESUME_DELAY
