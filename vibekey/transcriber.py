"""Local speech-to-text with faster-whisper (model stays loaded for low latency)."""
import logging
import re

import numpy as np
from faster_whisper import WhisperModel

from .config import (
    COMMIT_LAG, PARTIAL_CONTEXT, SAMPLE_RATE, WHISPER_COMPUTE, WHISPER_DEVICE,
    WHISPER_LANGUAGE, WHISPER_MODEL,
)
from .prosody import clause_mark, laugh_span

log = logging.getLogger(__name__)

# A period with almost no gap is Whisper splitting one word. A short pause is a
# comma. A longer one ends the sentence, and the pitch chooses . ? or !.
_FALSE_STOP = 0.2
_COMMA_PAUSE = 0.32
_SENTENCE_PAUSE = 0.5
_LAUGH = re.compile(r"ha(?:ha)*", re.IGNORECASE)
_PRONOUN = {"i": "I", "i'm": "I'm", "i've": "I've", "i'll": "I'll", "i'd": "I'd"}


def phrase_from_words(words: list[tuple[float, float, str]], audio: np.ndarray | None = None,
                      sample_rate: int = SAMPLE_RATE) -> str:
    """Rebuild one phrase from word timings, pauses, and (when given) the recording."""
    tokens = _prepare(words, audio, sample_rate)
    pieces: list[str] = []
    cap_next = True
    lower_next = False
    clause_start: float | None = None
    for index, (start, end, raw) in enumerate(tokens):
        gap = tokens[index + 1][0] - end if index + 1 < len(tokens) else float("inf")
        text = raw.strip()
        if lower_next and _sentence_case(text):
            text = text[:1].lower() + text[1:]
        lower_next = False
        text = _fix_pronoun(text)
        body, mark = _split_mark(text)
        if not body:
            continue
        if clause_start is None:
            clause_start = start
        if mark == "." and gap < _FALSE_STOP:
            mark = ""
            lower_next = True
        elif mark == "." and gap < _SENTENCE_PAUSE:
            mark = ","
            lower_next = True
        elif gap >= _SENTENCE_PAUSE and mark in {"", ".", ","}:
            mark = _sentence_mark(audio, sample_rate, clause_start, end)
        elif mark == "" and gap >= _COMMA_PAUSE:
            mark = ","
        if cap_next:
            body = _capitalize(body)
        body = _fix_brand(body)
        bare = re.sub(r"[^a-z0-9']", "", body.lower())
        previous = re.sub(r"[^a-z0-9']", "", pieces[-1].lower()) if pieces else ""
        if previous == bare and bare:
            continue
        pieces.append(body + mark)
        if mark in {".", "?", "!", "..."}:
            cap_next = True
            clause_start = None
        else:
            cap_next = False
    return " ".join(pieces)


def _prepare(words: list[tuple[float, float, str]], audio: np.ndarray | None,
             sample_rate: int) -> list[tuple[float, float, str]]:
    pending = [(float(start), float(end), text.strip()) for start, end, text in words if text.strip()]
    prepared: list[tuple[float, float, str]] = []
    index = 0
    while index < len(pending):
        start, end, text = pending[index]
        body, _mark = _split_mark(text)
        if not _is_laugh(body):
            prepared.append((start, end, text))
            index += 1
            continue
        last = index
        while last + 1 < len(pending):
            nxt = pending[last + 1]
            if nxt[0] - pending[last][1] > 0.35 or not _is_laugh(_split_mark(nxt[2])[0]):
                break
            last += 1
        span_end = pending[last][1]
        if audio is not None:
            limit = pending[last + 1][0] if last + 1 < len(pending) else span_end + 2.0
            span_end = laugh_span(audio, sample_rate, start, span_end, limit)
        heard = max(1, round(max(0.2, span_end - start) / 0.25))
        written = sum(_ha_count(_split_mark(pending[pos][2])[0]) for pos in range(index, last + 1))
        count = min(8, max(written, heard))
        prepared.append((start, span_end, "Ha" + "ha" * (count - 1)))
        index = last + 1
    return prepared


def _sentence_mark(audio: np.ndarray | None, sample_rate: int, start: float, end: float) -> str:
    if audio is None:
        return "."
    return clause_mark(audio, sample_rate, start, end)


def _split_mark(text: str) -> tuple[str, str]:
    if text.endswith("..."):
        return text[:-3], "..."
    if text and text[-1] in ".?!,":
        return text[:-1], text[-1]
    return text, ""


def _is_laugh(body: str) -> bool:
    return _LAUGH.fullmatch(body) is not None


def _ha_count(body: str) -> int:
    return len(re.findall(r"ha", body.lower()))


def _fix_pronoun(text: str) -> str:
    body, mark = _split_mark(text)
    replaced = _PRONOUN.get(body.lower())
    if replaced is None:
        return text
    return replaced + mark


def _sentence_case(text: str) -> bool:
    return len(text) >= 2 and text[0].isupper() and text[1].islower()


def _fix_brand(text: str) -> str:
    """Spoken 'SCOS' is the scOS brand, whatever case Whisper gives it."""
    return re.sub(r"(?i)(?<![A-Za-z])s\.?c\.?o\.?s(?![A-Za-z])", "scOS", text)


def _capitalize(text: str) -> str:
    for index, char in enumerate(text):
        if char.isalpha():
            if char.isupper():
                return text
            return text[:index] + char.upper() + text[index + 1:]
    return text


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
        chosen.append(_fix_brand(stripped))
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
            initial_prompt="Hahaha.",
            vad_parameters={"threshold": 0.3, "speech_pad_ms": 400, "min_speech_duration_ms": 80},
        )
        words: list[tuple[float, float, str]] = []
        for segment in segments:
            for word in segment.words or []:
                words.append((word.start, word.end, word.word))
        return phrase_from_words(words, audio)
