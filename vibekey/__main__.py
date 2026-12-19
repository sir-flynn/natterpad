"""VibeKey daemon: hold F13 to dictate. Release reviews the phrase. F14 deletes one word."""
import logging
import os
import queue
import threading
import time

from evdev import UInput

from .cleanup import append_words
from .config import (
    MAX_FAILURES, MIN_RECORDING_SECONDS, PARTIAL_INTERVAL, RESCAN_SECONDS, SAMPLE_RATE,
    STALE_SECONDS, TAIL_SECONDS,
)
from .cuts import add_cut, remove_cuts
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

    def current(self, generation: int) -> bool:
        with self._lock:
            return generation == self._generation

    def type_owned(self, rec: Recording, text: str) -> bool:
        """Add newly heard words to this utterance."""
        with self._lock:
            if rec.generation != self._generation:
                return False
            return self._edit(rec, typeable(append_words(rec.screen, text)))

    def settle(self, rec: Recording, reviewed: str) -> bool:
        """Turn this utterance into the full-phrase review, then leave one trailing space."""
        with self._lock:
            if rec.generation != self._generation:
                return False
            shown = typeable(reviewed).strip()
            shown = remove_cuts(shown, rec.screen, rec.cuts) if shown else rec.screen.strip()
            rec.cuts = []
            return self._edit(rec, shown + " " if shown else "")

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
            self._edit(rec, "")


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber,
              committed_until: float, final: bool) -> float:
    if rec.released_at and time.monotonic() - rec.released_at > STALE_SECONDS:
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if text and not session.type_owned(rec, text):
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
