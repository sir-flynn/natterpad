"""Local speech-to-text with faster-whisper (model stays loaded for low latency)."""
import logging

import numpy as np
from faster_whisper import WhisperModel

from .config import (
    COMMIT_LAG, PARTIAL_CONTEXT, SAMPLE_RATE, WHISPER_COMPUTE, WHISPER_DEVICE,
    WHISPER_LANGUAGE, WHISPER_MODEL,
)

log = logging.getLogger(__name__)


def select_new_words(words: list[tuple[float, float, str]], committed_until: float,
                     duration: float, final: bool, lag: float = COMMIT_LAG) -> tuple[str, float]:
    """Words stable enough to type. Times are seconds in the whole utterance."""
    limit = duration if final else duration - lag
    chosen: list[str] = []
    last_end = committed_until
    for start, end, text in words:
        stripped = text.strip()
        if not stripped or end <= committed_until + 0.02 or start < committed_until - 0.2:
            continue
        if not final and end > limit:
            continue
        chosen.append(stripped)
        last_end = max(last_end, end)
    if not chosen:
        return "", committed_until
    typed = " ".join(chosen)
    if committed_until > 0:
        typed = " " + typed
    return typed, last_end


class Transcriber:
    def __init__(self) -> None:
        log.info("loading whisper %s on %s (%s)", WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE)
        self._model = WhisperModel(WHISPER_MODEL, device=WHISPER_DEVICE, compute_type=WHISPER_COMPUTE)

    def extend(self, audio: np.ndarray, committed_until: float, final: bool) -> tuple[str, float]:
        """Typeable text that is new since committed_until, and the new watermark."""
        duration = len(audio) / SAMPLE_RATE
        if duration < 0.3 or (not final and duration < COMMIT_LAG + 0.2):
            return "", committed_until
        start = max(0.0, committed_until - PARTIAL_CONTEXT)
        offset = int(start * SAMPLE_RATE)
        words: list[tuple[float, float, str]] = []
        segments, _ = self._model.transcribe(
            audio[offset:], language=WHISPER_LANGUAGE, vad_filter=True, beam_size=1,
            word_timestamps=True, without_timestamps=False, condition_on_previous_text=False,
            temperature=0.0,
        )
        for segment in segments:
            for word in segment.words or []:
                words.append((start + word.start, start + word.end, word.word))
        return select_new_words(words, committed_until, duration, final)
