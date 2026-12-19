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
from .sessions import Sessions
from .stats import record_phrase
from .transcriber import Review, Transcriber

log = logging.getLogger(__name__)

_LAST_WORDS_SECONDS = 10.0  # for typing what was heard, before the process ends


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber,
              committed_until: float, final: bool) -> float:
    if session.stale(rec):
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if text:
        session.add_words(rec, text)
    return committed_until_next


def stream_utterance(rec: Recording, session: Dictation, transcriber: Transcriber) -> None:
    """Type words as they stabilise, then correct them."""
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
            return
        if len(rec.samples()) < MIN_RECORDING_SECONDS * SAMPLE_RATE:
            session.revert(rec)
            return
        pump(True)
        samples = rec.samples()
        review = transcriber.review(samples) if is_on("correction") else Review("", 0, 0)
        seconds = len(samples) / SAMPLE_RATE
        session.settle(rec, review.text, lambda: record_phrase(rec.screen, seconds, review.spoken, review.fillers,
                                                               rec.retyped))
        return


def _keep_words(rec: Recording, session: Dictation) -> None:
    """Finish with the words heard so far, which may not have been typed yet."""
    try:
        session.settle(rec, "", lambda: None)
    except Exception:
        log.exception("the words could not be typed")


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, sessions: Sessions,
                     on_fatal: Callable[[], None], on_done: Callable[[], None] = lambda: None) -> None:
    """Runs for ever. on_fatal must end the process, so it restarts with a fresh CUDA context.

    on_done is called after each phrase.
    """
    failures = 0
    while True:
        rec: Recording = jobs.get()
        session = sessions.current  # it can't change before this phrase is finished
        try:
            stream_utterance(rec, session, transcriber)
            failures = 0
        except Exception:
            failures += 1
            log.exception("dictation failed (%d in a row)", failures)
            _keep_words(rec, session)
            if failures >= MAX_FAILURES:
                session.wait_until_typed(_LAST_WORDS_SECONDS)
                on_fatal()
        finally:
            rec.stop()
            session.finish_job(rec)
            on_done()
