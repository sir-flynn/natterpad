"""Transcribes recordings as they arrive and hands the words to the session."""
import logging
import queue
import time
from collections.abc import Callable

from .config import (
    MAX_FAILURES, MIN_RECORDING_SECONDS, PARTIAL_INTERVAL, SAMPLE_RATE, TAIL_SECONDS,
)
from .dictation import Dictation
from .recording import Recording
from .settings import is_on
from .stats import record_phrase
from .transcriber import Review, Transcriber

log = logging.getLogger(__name__)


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
        review = transcriber.review(samples) if is_on("correction") else Review("", 0, 0)
        settled = session.settle(rec, review.text)
        record_phrase(rec.screen, len(samples) / SAMPLE_RATE, review.spoken, review.fillers, rec.retyped)
        return settled
    return False


def _keep_words(rec: Recording, session: Dictation) -> None:
    """Finish with the words heard so far, which may not have been typed yet."""
    try:
        session.settle(rec, "")
    except Exception:
        log.exception("the words could not be typed")


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, session: Dictation,
                     on_fatal: Callable[[], None], on_done: Callable[[], None] = lambda: None) -> None:
    """Runs for ever. on_fatal must end the process, so it restarts with a fresh CUDA context.

    on_done is called after each phrase.
    """
    failures = 0
    while True:
        rec: Recording = jobs.get()
        try:
            stream_utterance(rec, session, transcriber)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            _keep_words(rec, session)
            if failures >= MAX_FAILURES:
                on_fatal()
        finally:
            rec.stop()
            session.finish_job(rec)
            on_done()
