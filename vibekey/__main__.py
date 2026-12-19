"""VibeKey daemon: hold F13 to dictate into the focused window. F14 deletes it."""
import logging
import os
import queue
import threading
import time

from evdev import UInput

from .config import MAX_FAILURES, RESCAN_SECONDS, STALE_SECONDS
from .keypad import Keypad, find_keyboard
from .recorder import Recording, secure_runtime_dir, start_recording
from .transcriber import Transcriber
from .typer import Typer

log = logging.getLogger("vibekey")


class Dictation:
    """Hold-to-talk session. F14 drops anything still in flight and deletes the last result."""

    def __init__(self, jobs: queue.Queue, typer: Typer) -> None:
        self._jobs = jobs
        self._typer = typer
        self._lock = threading.Lock()
        self._rec: Recording | None = None
        self._generation = 0
        self._inflight = 0
        self._typing = False
        self._typed = 0

    def press(self) -> None:
        with self._lock:
            if not self._rec:
                self._rec = start_recording()

    def release(self) -> None:
        with self._lock:
            if not self._rec:
                return
            self._rec.release()
            self._rec.generation = self._generation
            self._inflight += 1
            self._jobs.put(self._rec)
            self._rec = None

    def cancel(self) -> None:
        with self._lock:
            self._generation += 1
            held = self._rec
            self._rec = None
            typing = self._typing
            inflight = self._inflight
            typed = 0 if typing or inflight else self._typed
            if typed:
                self._typed = 0
        if held:
            held.abort()
        if typed:
            self._typer.backspace(typed)

    def begin_type(self, generation: int) -> bool:
        with self._lock:
            if generation != self._generation:
                return False
            self._typing = True
            return True

    def end_type(self, generation: int, keystrokes: int) -> None:
        undo = 0
        with self._lock:
            self._typing = False
            if generation != self._generation:
                undo = keystrokes
            elif keystrokes:
                self._typed = keystrokes
        if undo:
            self._typer.backspace(undo)

    def finish_job(self) -> None:
        with self._lock:
            self._inflight = max(0, self._inflight - 1)


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, session: Dictation, typer: Typer) -> None:
    failures = 0
    while True:
        rec: Recording = jobs.get()
        try:
            wav = rec.finish()
            if not wav:
                continue
            text = transcriber.transcribe(wav)
            age = time.monotonic() - rec.released_at
            if age > STALE_SECONDS:
                log.warning("dropping transcript finished %.1fs after release (focus may have moved)", age)
            elif text and session.begin_type(rec.generation):
                typed = 0
                try:
                    typed = typer.type(text + " ")
                finally:
                    session.end_type(rec.generation, typed)
            elif text:
                log.info("dropped cancelled transcript")
            log.info("transcribed %d chars, %.2fs after release", len(text), age)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            if failures >= MAX_FAILURES:
                os._exit(1)  # let systemd restart with a fresh CUDA context
        finally:
            rec.discard()
            session.finish_job()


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
