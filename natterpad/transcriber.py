"""Local speech-to-text with faster-whisper."""
import logging
import re
from collections.abc import Callable, Iterable
from typing import NamedTuple

import numpy as np
from faster_whisper import WhisperModel

from .cleanup import (
    FALSE_STOP, SENTENCE_MARKS, Word, capitalize, count_fillers, drop_disfluencies, is_filler, is_repeat, is_stuck,
    split_mark,
)
from .clock_times import write_times
from .config import (
    COMMIT_LAG, PARTIAL_CONTEXT, SAMPLE_RATE, WHISPER_LANGUAGE,
)
from .habits import said_twice
from .name_matcher import spell_names
from .names import load_names
from .prosody import laugh_span
from .sayings import write_sayings
from .spelling import respell
from .thinking import Timing, time_words
from .tone import Voice
from .trail import opening

log = logging.getLogger(__name__)

# A short pause is a comma. A longer one ends the sentence, with a full stop unless the words or the voice
# say otherwise.
_COMMA_PAUSE = 0.32
_BEFORE_WORD, _AFTER_WORD = 0.1, 0.15  # a word is heard for a little longer than Whisper says
_SENTENCE_PAUSE = 0.5
# Sensitive enough for whispers. Below a threshold of 0.2, it also lets hums and breaths through, which
# Whisper turns into "Thank you." Once speech has begun, only near certainty that it has ended stops it.
_SPEECH_FILTER = {"threshold": 0.2, "neg_threshold": 0.01, "speech_pad_ms": 400, "min_speech_duration_ms": 80}
# How much is left to chance in the choice of words. In long phrases, Whisper can get stuck on a few of them and lose
# the rest. Only then is the phrase heard again, with more chance each time that it still repeats itself.
_CHANCES = (0.0, (0.2, 0.4, 0.6))
_TYPED = 0.02  # a word that ends no later than this after the last typed one is that one
_OVERLAP = 0.2  # and one that starts this much before its end has been typed too
_LAUGH = re.compile(r"ha(?:ha)*", re.IGNORECASE)
_ANSWER = re.compile(r"uh-(?:huh|uh|oh)", re.IGNORECASE)  # these mean something, unlike "uh"
_DOUBLES = {"boo", "bye", "chop", "hush", "knock", "night", "tut", "win"}  # said twice, they are one word
_PRONOUN = {"i": "I", "i'm": "I'm", "i've": "I've", "i'll": "I'll", "i'd": "I'd"}

_EndMark = Callable[[str, str, float, float], str]


def phrase_from_words(words: list[tuple[float, float, str]], audio: np.ndarray | None = None,
                      sample_rate: int = SAMPLE_RATE, end_mark: _EndMark | None = None) -> str:
    """Rebuild one phrase from word timings, pauses, and (when given) the recording.

    end_mark may change the mark of a sentence, given its words, that mark, its start and its end.
    """
    tokens = drop_disfluencies(_prepare(words, audio, sample_rate))
    pieces: list[str] = []
    cap_next = True
    lower_next = False
    first, began = 0, 0.0  # where the sentence starts in pieces and in the recording
    for index, (start, end, raw) in enumerate(tokens):
        gap = tokens[index + 1][0] - end if index + 1 < len(tokens) else float("inf")
        text = raw.strip()
        if lower_next and _sentence_case(text):
            text = text[:1].lower() + text[1:]
        lower_next = False
        text = _fix_pronoun(text)
        body, mark = split_mark(text)
        if not body:
            continue
        # A pause in the middle of a sentence says nothing about how it ends.
        ended = mark in SENTENCE_MARKS or index == len(tokens) - 1
        if mark == "." and gap < FALSE_STOP:
            mark = ""
            lower_next = True
        elif mark == "." and gap < _SENTENCE_PAUSE:
            mark = ","
            lower_next = True
        elif gap >= _SENTENCE_PAUSE and mark in {"", ".", ","}:
            mark = "."
        elif mark == "" and gap >= _COMMA_PAUSE:
            mark = ","
        if cap_next:
            body = capitalize(body)
            first, began = len(pieces), start
        if end_mark and ended and mark in SENTENCE_MARKS:
            mark = end_mark(" ".join([*pieces[first:], body]), mark, began, min(end + _AFTER_WORD, end + gap))
        pieces.append(body + mark)
        if mark in {".", "?", "!", "..."}:
            cap_next = True
        else:
            cap_next = False
    return write_times(spell_names(write_sayings(" ".join(pieces))))


def _prepare(words: list[tuple[float, float, str]], audio: np.ndarray | None,
             sample_rate: int) -> list[tuple[float, float, str]]:
    pending = [(float(start), float(end), text.strip()) for start, end, text in words if text.strip()]
    prepared: list[tuple[float, float, str]] = []
    index = 0
    while index < len(pending):
        start, end, text = pending[index]
        body, _mark = split_mark(text)
        if not _is_laugh(body):
            prepared.append((start, end, text))
            index += 1
            continue
        last = index
        while last + 1 < len(pending):
            nxt = pending[last + 1]
            if nxt[0] - pending[last][1] > 0.35 or not _is_laugh(split_mark(nxt[2])[0]):
                break
            last += 1
        span_end = pending[last][1]
        if audio is not None:
            limit = pending[last + 1][0] if last + 1 < len(pending) else span_end + 2.0
            span_end = laugh_span(audio, sample_rate, start, span_end, limit)
        heard = max(1, round(max(0.2, span_end - start) / 0.25))
        written = sum(_ha_count(split_mark(pending[pos][2])[0]) for pos in range(index, last + 1))
        count = min(8, max(written, heard))
        prepared.append((start, span_end, "Ha" + "ha" * (count - 1)))
        index = last + 1
    return prepared


def _is_laugh(body: str) -> bool:
    return _LAUGH.fullmatch(body) is not None


def _ha_count(body: str) -> int:
    return len(re.findall(r"ha", body.lower()))


def _fix_pronoun(text: str) -> str:
    body, mark = split_mark(text)
    replaced = _PRONOUN.get(body.lower())
    if replaced is None:
        return text
    return replaced + mark


def _sentence_case(text: str) -> bool:
    return text == "A" or (len(text) >= 2 and text[0].isupper() and text[1].islower())


def whole_words(pieces: Iterable[Word], typed_until: float = float("-inf")) -> list[Word]:
    """Whisper splits "mid-sentence" and "1.5" in two. The second piece then has no space before it.

    A first piece that has been typed already is left alone, and so are stutters and fillers, which are
    removed later.
    """
    words: list[Word] = []
    for start, end, text in pieces:
        if words and text.strip() and not text[0].isspace():
            first, last, before = words[-1]
            if is_filler(before.strip()) and not any(map(str.isalnum, text)):
                continue  # the dash of "Um-"
            typed = last <= typed_until + _TYPED or first < typed_until - _OVERLAP
            if not typed and _belongs(before.strip(), text):
                words[-1] = first, end, before + text
                continue
        words.append((start, end, text))
    return words


def _belongs(before: str, piece: str) -> bool:
    if is_filler(before):
        return _ANSWER.fullmatch(before + piece.rstrip(".,?!")) is not None
    double = piece.startswith("-") and piece.strip("-.,?!").lower() in _DOUBLES
    return double or _is_laugh(before.rpartition("-")[2]) or not is_repeat(before, piece)


def select_new_words(words: list[tuple[float, float, str]], committed_until: float,
                     duration: float, final: bool, lag: float = COMMIT_LAG) -> tuple[str, float]:
    """Words stable enough to type. Times are seconds in the whole utterance."""
    limit = duration if final else duration - lag
    chosen: list[tuple[float, float, str]] = []
    last_end = committed_until
    for start, end, text in words:
        stripped = text.strip()
        if not stripped or end <= committed_until + _TYPED or start < committed_until - _OVERLAP:
            continue
        if not final and end > limit:
            continue
        chosen.append((start, end, stripped))
        last_end = max(last_end, end)
    return " ".join(text for _, _, text in drop_disfluencies(chosen)), last_end


class Review(NamedTuple):
    text: str
    spoken: int  # words heard, fillers included
    fillers: int
    opening: str = ""  # its first word as written in the middle of a sentence, if that differs
    timing: Timing = Timing()
    twice: frozenset[str] = frozenset()  # what was said twice in a row and could be meant


class Transcriber:
    def __init__(self, model: WhisperModel, voice: Voice | None = None, other_voice: Voice | None = None) -> None:
        """The same voice is louder in the keypad's microphone than in another one, so each has its own."""
        self._voice = voice or Voice()
        self._other_voice = other_voice or Voice()
        self.use(model)

    def use(self, model: WhisperModel) -> None:
        """Change to another model. A transcription that has started keeps its own."""
        self._model = model

    @property
    def awake(self) -> bool:
        return self._model.model.model_is_loaded

    def sleep(self) -> bool:
        """Move the model from the GPU to ordinary memory, so it is quick to fetch. False if it isn't on the GPU."""
        model = self._model.model
        if model.device != "cuda" or not model.model_is_loaded:
            return False
        model.unload_model(to_cpu=True)
        return True

    def wake(self) -> bool:
        """Put the model back on the GPU. False if it was there. Raises RuntimeError if it doesn't fit."""
        if self.awake:
            return False
        self._model.model.load_model()
        return True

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
            temperature=0.0, vad_parameters=_SPEECH_FILTER,
        )
        for segment in segments:
            pieces = ((start + word.start, start + word.end, word.word) for word in segment.words or [])
            words += whole_words(pieces, committed_until)
        text, watermark = select_new_words(words, committed_until, duration, final)
        before = next((word.strip() for _, end, word in reversed(words) if end <= committed_until + _TYPED), ".")
        return respell(text, before), watermark

    def review(self, audio: np.ndarray, keypad: bool = True) -> Review:
        """The whole utterance again, with punctuation that matches the pauses. Empty if Whisper got stuck."""
        if len(audio) / SAMPLE_RATE < 0.3:
            return Review("", 0, 0)
        words = next((words for words in (self._hear(audio, chance) for chance in _CHANCES)
                      if not is_stuck(phrase_from_words(words, audio))), None)
        if words is None:
            log.warning("the review repeated itself; keeping the live text")
            return Review("", 0, 0)

        voice = self._voice if keypad else self._other_voice

        def end_mark(sentence: str, mark: str, start: float, end: float) -> str:
            speech = audio[int(max(0.0, start - _BEFORE_WORD) * SAMPLE_RATE):int(end * SAMPLE_RATE)]
            return voice.mark(sentence, mark, speech, SAMPLE_RATE)

        text = phrase_from_words(words, audio, end_mark=end_mark)
        first = opening(text, load_names(), self._model.hf_tokenizer.token_to_id)
        return Review(respell(text), len(words), count_fillers(words), respell(first), time_words(words),
                      said_twice(words))

    def _hear(self, audio: np.ndarray, chance: float | tuple[float, ...]) -> list[Word]:
        segments, _ = self._model.transcribe(
            audio, language=WHISPER_LANGUAGE, vad_filter=True, beam_size=5,
            word_timestamps=True, without_timestamps=False, condition_on_previous_text=True,
            temperature=chance, hallucination_silence_threshold=2.0,
            initial_prompt="Hahaha.",
            vad_parameters=_SPEECH_FILTER,
        )
        words: list[Word] = []
        for segment in segments:
            words += whole_words((word.start, word.end, word.word) for word in segment.words or [])
        return words
