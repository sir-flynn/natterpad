"""VibeKey daemon: hold F13 to dictate into the focused window. F14 deletes it."""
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
from .typer import Typer

log = logging.getLogger("vibekey")


class Dictation:
    """Hold-to-talk session. Words are typed while F13 is held. F14 deletes the latest one."""

    def __init__(self, jobs: queue.Queue, typer: Typer) -> None:
        self._jobs = jobs
        self._typer = typer
        self._lock = threading.Lock()
        self._rec: Recording | None = None
        self._generation = 0
        self._live: list[Recording] = []
        self._typed = 0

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
        with self._lock:
            self._generation += 1
            held = self._rec
            self._rec = None
            live = list(self._live)
            keys = sum(rec.typed for rec in live)
            if held is not None and held not in live:
                keys += held.typed
            for rec in live:
                rec.typed = 0
            if held is not None:
                held.typed = 0
            if keys == 0 and not live and held is None:
                keys = self._typed
                self._typed = 0
        for rec in live:
            rec.abort()
        if held is not None and held not in live:
            held.abort()
        if keys:
            self._typer.backspace(keys)

    def current(self, generation: int) -> bool:
        with self._lock:
            return generation == self._generation

    def add_keys(self, rec: Recording, count: int) -> bool:
        with self._lock:
            if rec.generation != self._generation:
                return False
            rec.typed += count
            return True

    def finish_job(self, rec: Recording, keep: bool) -> None:
        with self._lock:
            if rec in self._live:
                self._live.remove(rec)
            if keep and rec.generation == self._generation and rec.typed:
                self._typed = rec.typed

    def revert(self, rec: Recording) -> None:
        with self._lock:
            count = rec.typed
            rec.typed = 0
        if count:
            self._typer.backspace(count)


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber, typer: Typer,
              committed_until: float, final: bool) -> float:
    if rec.released_at and time.monotonic() - rec.released_at > STALE_SECONDS:
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if not text or not session.current(rec.generation):
        return committed_until
    typed = typer.type(text)
    if not session.add_keys(rec, typed):
        typer.backspace(typed)
        return committed_until
    return committed_until_next


def stream_utterance(rec: Recording, session: Dictation, transcriber: Transcriber, typer: Typer) -> bool:
    """Type words as they stabilise. Returns True when the utterance should stay undoable."""
    committed_until = 0.0
    seen = -1

    def pump(final: bool) -> None:
        nonlocal committed_until, seen
        count = len(rec.samples())
        if not final and count == seen:
            return
        seen = count
        committed_until = _type_new(rec, session, transcriber, typer, committed_until, final)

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
        if rec.typed and session.current(rec.generation):
            typed = typer.type(" ")
            if not session.add_keys(rec, typed):
                typer.backspace(typed)
                return False
        return session.current(rec.generation)
    return False


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, session: Dictation, typer: Typer) -> None:
    failures = 0
    while True:
        rec: Recording = jobs.get()
        keep = False
        try:
            keep = stream_utterance(rec, session, transcriber, typer)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            if failures >= MAX_FAILURES:
                os._exit(1)  # let systemd restart with a fresh CUDA context
        finally:
            rec.stop()
            session.finish_job(rec, keep)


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
                              args=(jobs, Transcriber(), session, typer))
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
