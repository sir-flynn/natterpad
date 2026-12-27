"""Transcribes recordings as they arrive and hands the words to the session."""
import logging
import queue
import time
from collections.abc import Callable

import numpy as np

from .config import (
    MAX_FAILURES, MIN_RECORDING_SECONDS, PARTIAL_INTERVAL, SAMPLE_RATE, TAIL_SECONDS,
)
from .dictation import Dictation, NotResponding
from .live_count import LiveCount
from .recording import Recording
from .settings import gpu_sleep_seconds, is_on
from .sessions import Sessions
from .stats import record_phrase
from .thinking import Thinking, Timing
from .transcriber import Review, Transcriber

log = logging.getLogger(__name__)

Measure = Callable[[str, Timing], dict[str, float] | None]  # how a phrase's words flow, if that is wanted

NO_ROOM = ("There is too little free GPU memory for the speech model. "
           "Close an app that uses a lot of it, then try again.")

_LAST_WORDS_SECONDS = 10.0  # for typing what was heard, before the process ends
_HELD_LONG_ENOUGH = 1.0  # for some sound to arrive, even from a microphone that starts slowly
_IDLE_LOOK = 10.0  # between looks at whether the model has been idle for long enough
_WAKE_SECONDS = 3.0  # after the key release; another app may be about to let go of the GPU memory
_WAKE_RETRY = 0.25
_TELL_AGAIN = 9.0  # just before the notice would go away


def _out_of_memory(err: Exception) -> bool:
    """Other apps have filled the GPU, which starting again would not change."""
    return isinstance(err, RuntimeError) and "out of memory" in str(err)


def _type_new(rec: Recording, session: Dictation, transcriber: Transcriber,
              committed_until: float, final: bool, even_if_late: bool = False) -> float:
    if session.stale(rec) and not even_if_late:
        log.warning("dropping transcript tail finished %.1fs after release", time.monotonic() - rec.released_at)
        session.lose_words(rec)
        return committed_until
    text, committed_until_next = transcriber.extend(rec.samples(), committed_until, final)
    if text:
        session.add_words(rec, text)
    return committed_until_next


def _live_words_still_needed(rec: Recording, session: Dictation, review: Review) -> bool:
    """True when settle may keep the live words, which still need the tail pump(True) would have typed."""
    if not review.text or getattr(rec, "cuts", None) or getattr(rec, "away_at", 0):
        return True
    keeps = getattr(session, "keeps_live_text", None)
    if callable(keeps):
        kept = keeps(rec)
        if kept is True or kept is False:
            return kept
    return bool(session.stale(rec) or getattr(rec, "disturbed", False))


def stream_utterance(rec: Recording, session: Dictation, transcriber: Transcriber, live: LiveCount,
                     measure: Measure) -> None:
    """Type words as they stabilise, then correct them."""
    committed_until = 0.0
    seen = -1

    def pump(final: bool, even_if_late: bool = False) -> None:
        nonlocal committed_until, seen
        count = len(rec.samples())
        if not final and count == seen:
            return
        seen = count
        committed_until = _type_new(rec, session, transcriber, committed_until, final, even_if_late)
        live.update(rec, rec.text, count / SAMPLE_RATE, committed_until)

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
            break
        if len(rec.samples()) < MIN_RECORDING_SECONDS * SAMPLE_RATE:
            _explain_too_short(rec)
            session.revert(rec)
            live.drop(rec)
            return
        correcting = is_on("correction")
        if not correcting:
            pump(True)
        samples = rec.samples()
        review = transcriber.review(samples, rec.keypad) if correcting else Review("", 0, 0)
        if correcting and _live_words_still_needed(rec, session, review):
            # The review is not going to replace the live words, so they still need their tail.
            pump(True, even_if_late=True)
        rec.opening = review.opening
        seconds = len(samples) / SAMPLE_RATE
        if not (review.text or rec.text):
            log.info("no words were heard in %.1fs of sound, at %.0f%% of full volume", seconds,
                     100 * float(np.abs(samples).max()))
        else:
            log.info("%.1fs of sound; its words were ready %.1fs after the key was let go", seconds,
                     time.monotonic() - rec.released_at)
        _settle(rec, session, live, review.text,
                lambda: record_phrase(rec.screen, seconds, review.spoken, review.fillers, rec.retyped,
                                      measure(rec.screen, review.timing)))
        return
    live.drop(rec)


def _begin(thinking: Thinking) -> Measure:
    if is_on("mind") and is_on("stats"):
        thinking.begin()
        return thinking.measure
    thinking.forget()
    return lambda _text, _timing: None


def _settle(rec: Recording, session: Dictation, live: LiveCount, reviewed: str, on_typed: Callable[[], None]) -> None:
    """Until it is typed, the phrase stays in the live count."""
    def typed() -> None:
        live.drop(rec)  # first, so that it is never counted twice
        on_typed()

    session.settle(rec, reviewed, typed)
    if not rec.text.strip():  # then nothing is typed
        live.drop(rec)


def _explain_too_short(rec: Recording) -> None:
    held = rec.released_at - rec.pressed_at
    if held < _HELD_LONG_ENOUGH:
        log.info("the talk key was let go too soon for a phrase")
    else:
        log.warning("the key was held for %.1fs, but the microphone sent only %.1fs of sound", held,
                    len(rec.samples()) / SAMPLE_RATE)


def _keep_words(rec: Recording, session: Dictation, live: LiveCount) -> None:
    """Finish with the words heard so far, which may not have been typed yet."""
    session.lose_words(rec)
    try:
        _settle(rec, session, live, "", lambda: None)
    except Exception:
        live.drop(rec)
        log.exception("the words could not be typed")


def _next_phrase(jobs: queue.Queue, transcriber: Transcriber) -> Recording:
    """Wait for a phrase. If none comes for long enough, the model gives up its GPU memory meanwhile."""
    idle_since = time.monotonic()
    while True:
        try:
            return jobs.get(timeout=_IDLE_LOOK)
        except queue.Empty:
            limit = gpu_sleep_seconds()
        if limit is None or time.monotonic() - idle_since < limit:
            continue
        if not _rest(transcriber):
            idle_since = time.monotonic()  # leave it for a while


def _rest(transcriber: Transcriber) -> bool:
    """Free the GPU memory. False if that failed."""
    try:
        if transcriber.sleep():
            log.info("the speech model is asleep, and its GPU memory is free")
        return True
    except Exception:
        log.exception("the speech model could not leave the GPU")
        return False


def _wake(rec: Recording, transcriber: Transcriber, on_room: Callable[[str | None], None]) -> None:
    """Keep trying while the user speaks and for a moment afterwards, as the phrase is being recorded meanwhile.

    The user is told in good time, so as not to speak for minutes in vain.
    """
    told = False
    tell_at = time.monotonic() + _WAKE_SECONDS
    while True:
        try:
            if transcriber.wake():
                log.info("the speech model is awake")
            if told:
                on_room(None)
            return
        except RuntimeError as err:
            now = time.monotonic()
            if not _out_of_memory(err) or rec.aborted or (rec.released and now - rec.released_at > _WAKE_SECONDS):
                raise
            if now > tell_at:
                on_room(NO_ROOM)
                told = True
                tell_at = now + _TELL_AGAIN
            time.sleep(_WAKE_RETRY)


def dictation_worker(jobs: queue.Queue, transcriber: Transcriber, sessions: Sessions,
                     on_fatal: Callable[[], None], on_done: Callable[[], None],
                     on_room: Callable[[str | None], None]) -> None:
    """Runs for ever. on_fatal must end the process, so it restarts with a fresh CUDA context.

    on_done is called after each phrase, and on_room with advice when the GPU has no room for the model.
    If room is found after all, on_room is called with None.
    """
    failures = 0
    live, thinking = LiveCount(), Thinking()
    live.clear()
    while True:
        rec = _next_phrase(jobs, transcriber)
        session = sessions.current  # it can't change before this phrase is finished
        no_room = False
        try:
            measure = _begin(thinking)
            _wake(rec, transcriber, on_room)
            stream_utterance(rec, session, transcriber, live, measure)
            failures = 0
        except NotResponding:
            log.warning("a phrase was given up, as the program it was typed into did not respond")
            session.lose_words(rec)  # typing the rest could repeat what the program still shows later
            live.drop(rec)
        except Exception as err:
            no_room = _out_of_memory(err)
            if no_room:
                log.warning("words were lost, as the GPU has no room for the speech model")
            else:
                failures += 1
                log.exception("dictation failed (%d in a row)", failures)
            _keep_words(rec, session, live)
            if failures >= MAX_FAILURES:
                session.wait_until_typed(_LAST_WORDS_SECONDS)
                on_fatal()
        finally:
            rec.stop()
            session.finish_job(rec)
            thinking.end()
            on_done()
            del rec  # so that its sound and words don't stay in memory until the next phrase
        if no_room:
            _rest(transcriber)  # whatever is left of it there, so that the next phrase starts afresh
            on_room(NO_ROOM)
