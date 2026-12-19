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
from .dictation import Dictation
from .focus import DesktopFocus
from .keypad import Keypad, find_keyboard
from .recorder import Recording, start_recording
from .stats import record_phrase
from .transcriber import Transcriber
from .typer import Typer

log = logging.getLogger("vibekey")


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber,
              committed_until: float, final: bool) -> float:
    if session.stale(rec):
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if text:
        session.add_words(rec, text)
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

    while not rec.aborted:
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
        if rec.aborted:
            return False
        if len(rec.samples()) < MIN_RECORDING_SECONDS * SAMPLE_RATE:
            session.revert(rec)
            return False
        pump(True)
        samples = rec.samples()
        review = transcriber.review(samples)
        settled = session.settle(rec, review.text)
        record_phrase(rec.screen, len(samples) / SAMPLE_RATE, review.spoken, review.fillers, rec.retyped)
        return settled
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
    jobs: queue.Queue = queue.Queue()
    session = Dictation(jobs, Typer(), DesktopFocus(), start_recording, STALE_SECONDS)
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
            keypad = Keypad(dev, passthrough, session.press, session.release, session.cancel,
                            session.disturb)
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
