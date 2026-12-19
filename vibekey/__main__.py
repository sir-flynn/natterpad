"""VibeKey daemon: hold F13 to dictate. Release reviews the phrase. F14 deletes one word."""
import logging
import os
import queue
import threading
import time

from evdev import UInput

from .config import (
    MAX_FAILURES, MIN_RECORDING_SECONDS, PARTIAL_INTERVAL, RESCAN_SECONDS, SAMPLE_RATE,
    STALE_SECONDS, TAIL_SECONDS,
)
from .keypad import Keypad, find_keyboard
from .recorder import Recording, secure_runtime_dir, start_recording
from .transcriber import Transcriber
from .typer import Typer, typeable

log = logging.getLogger("vibekey")


def drop_last_word(text: str) -> tuple[str, str]:
    """Return the text with its last word removed, and the removed piece."""
    if not text:
        return "", ""
    index = len(text)
    while index > 0 and text[index - 1].isspace():
        index -= 1
    while index > 0 and not text[index - 1].isspace():
        index -= 1
    return text[:index], text[index:]


class Dictation:
    """Hold-to-talk session. Words appear while F13 is held. F14 removes one word."""

    def __init__(self, jobs: queue.Queue, typer: Typer) -> None:
        self._jobs = jobs
        self._typer = typer
        self._lock = threading.Lock()
        self._rec: Recording | None = None
        self._generation = 0
        self._live: list[Recording] = []
        self._screen = ""

    def press(self) -> None:
        with self._lock:
            if self._rec is not None:
                return
        rec = start_recording()
        if rec is None:
            return
        with self._lock:
            if self._rec is not None:
                rec.abort()
                return
            rec.generation = self._generation
            self._rec = rec
            self._live.append(rec)
            self._jobs.put(rec)

    def release(self) -> None:
        with self._lock:
            rec = self._rec
            self._rec = None
        if rec:
            rec.release()

    def cancel(self) -> None:
        """Delete the previous dictated word. One press, one word."""
        with self._lock:
            remaining, removed = drop_last_word(self._screen)
            if not removed:
                return
            self._screen = remaining
            for rec in self._live:
                if rec.screen.endswith(removed):
                    rec.screen = rec.screen[:-len(removed)]
                    rec.dropped += 1
                    break
            self._typer.backspace(len(removed))

    def current(self, generation: int) -> bool:
        with self._lock:
            return generation == self._generation

    def type_owned(self, rec: Recording, text: str) -> bool:
        shown = typeable(text)
        if not shown:
            return True
        with self._lock:
            if rec.generation != self._generation:
                return False
            self._typer.type(shown)
            rec.screen += shown
            self._screen += shown
            return True

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Replace this utterance with the full-phrase review, then leave one trailing space."""
        shown = typeable(reviewed).strip()
        with self._lock:
            if rec.generation != self._generation:
                return False
            if not shown or shown == rec.screen.strip():
                if rec.screen and not rec.screen.endswith(" "):
                    self._typer.type(" ")
                    rec.screen += " "
                    self._screen += " "
                rec.dropped = 0
                return True
            old = rec.screen
            if old and self._screen.endswith(old):
                self._screen = self._screen[:-len(old)]
            elif old:
                return False
            if old:
                self._typer.backspace(len(old))
            shown += " "
            self._typer.type(shown)
            rec.screen = shown
            self._screen += shown
            for _ in range(rec.dropped):
                remaining, removed = drop_last_word(self._screen)
                if not removed:
                    break
                self._screen = remaining
                if rec.screen.endswith(removed):
                    rec.screen = rec.screen[:-len(removed)]
                self._typer.backspace(len(removed))
            rec.dropped = 0
            return True

    def finish_job(self, rec: Recording) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)

    def revert(self, rec: Recording) -> None:
        with self._lock:
            old = rec.screen
            if old and self._screen.endswith(old):
                self._screen = self._screen[:-len(old)]
            rec.screen = ""
        if old:
            self._typer.backspace(len(old))


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber,
              committed_until: float, final: bool) -> float:
    if rec.released_at and time.monotonic() - rec.released_at > STALE_SECONDS:
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if not text or not session.type_owned(rec, text):
        return committed_until
    return committed_until_next


def stream_utterance(rec: Recording, session: Dictation, transcriber: Transcriber) -> bool:
    """Type words as they stabilise. Returns True when the utterance should stay undoable."""
    committed_until = 0.0
    seen = -1

    def pump(final: bool) -> None:
        nonlocal committed_until, seen
        count = len(rec.samples())
        if not final and count == seen:
            return
        seen = count
        committed_until = _type_new(rec, session, transcriber, committed_until, final)

    while not rec.aborted and session.current(rec.generation):
        if not rec.released:
            rec.wait(PARTIAL_INTERVAL)
            pump(False)
            continue
        remaining = TAIL_SECONDS - (time.monotonic() - rec.released_at)
        if remaining > 0:
            time.sleep(remaining)
            pump(False)
            continue
        rec.stop()
        if rec.aborted or not session.current(rec.generation):
            return False
        if len(rec.samples()) < MIN_RECORDING_SECONDS * SAMPLE_RATE:
            session.revert(rec)
            return False
        pump(True)
        reviewed = transcriber.review(rec.samples())
        return session.settle(rec, reviewed) and session.current(rec.generation)
    return False


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, session: Dictation) -> None:
    failures = 0
    while True:
        rec: Recording = jobs.get()
        try:
            stream_utterance(rec, session, transcriber)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            if failures >= MAX_FAILURES:
                os._exit(1)  # let systemd restart with a fresh CUDA context
        finally:
            rec.stop()
            session.finish_job(rec)


def wait_for_keyboard():
    while not (dev := find_keyboard()):
        time.sleep(RESCAN_SECONDS)
    return dev


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    secure_runtime_dir()
    jobs: queue.Queue = queue.Queue()
    typer = Typer()
    session = Dictation(jobs, typer)
    worker = threading.Thread(target=dictation_worker, daemon=True,
                              args=(jobs, Transcriber(), session))
    worker.start()
    dev = wait_for_keyboard()
    passthrough = UInput.from_device(dev, name="vibekey-passthrough")
    log.info("dictation ready")
    while True:
        dev = dev or wait_for_keyboard()
        keypad = None
        try:
            keypad = Keypad(dev, passthrough, session.press, session.release, session.cancel)
            log.info("attached to %s", dev.path)
            keypad.run()
        except OSError as err:
            log.warning("keypad lost: %s", err)
        finally:
            if keypad:
                keypad.close()
            else:
                dev.close()
            session.release()
        dev = None
        time.sleep(RESCAN_SECONDS)


if __name__ == "__main__":
    main()
