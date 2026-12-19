"""Local speech-to-text with faster-whisper (model stays loaded for low latency)."""
import logging

import numpy as np
from faster_whisper import WhisperModel

from .config import (
    COMMIT_LAG, PARTIAL_CONTEXT, SAMPLE_RATE, WHISPER_COMPUTE, WHISPER_DEVICE,
    WHISPER_LANGUAGE, WHISPER_MODEL,
)

log = logging.getLogger(__name__)


def phrase_from_words(words: list[tuple[float, float, str]]) -> str:
    """Rebuild one phrase. A full stop stays only when the speaker actually paused."""
    pieces: list[str] = []
    lowered_next = False
    for index, (_start, end, raw) in enumerate(words):
        token = raw.strip()
        if not token:
            continue
        gap = words[index + 1][0] - end if index + 1 < len(words) else 1.0
        false_stop = token.endswith(".") and not token.endswith("...") and token.count(".") == 1 and len(token) > 2
        if false_stop and gap < 0.45:
            token = token[:-1]
            if gap >= 0.25:
                token += ","
            lowered_next = True
        else:
            if lowered_next and token[:1].isupper() and token[1:2].islower():
                token = token[:1].lower() + token[1:]
            lowered_next = False
        bare = token.rstrip(",.").lower()
        if pieces and pieces[-1].rstrip(",.").lower() == bare:
            continue
        pieces.append(token)
    return " ".join(pieces)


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

    def review(self, audio: np.ndarray) -> str:
        """One pass over the whole utterance, then punctuation that matches the pauses."""
        if len(audio) / SAMPLE_RATE < 0.3:
            return ""
        segments, _ = self._model.transcribe(
            audio, language=WHISPER_LANGUAGE, vad_filter=True, beam_size=5,
            word_timestamps=True, without_timestamps=False, condition_on_previous_text=True,
            temperature=0.0, hallucination_silence_threshold=2.0,
        )
        words: list[tuple[float, float, str]] = []
        for segment in segments:
            for word in segment.words or []:
                words.append((word.start, word.end, word.word))
        return phrase_from_words(words)
