"""How a sentence sounded, next to how this person usually sounds. Only numbers are kept, and only in memory."""
from collections import deque
from typing import NamedTuple

import numpy as np

from .questions import is_question

_FRAME, _HOP, _TAIL = 0.04, 0.01, 0.15  # seconds
_LONGEST = 20.0  # seconds; of a longer sentence, only the end is listened to
_LOWEST, _HIGHEST = 65, 400  # Hz
_VOICED = 0.55  # how alike one wave is to the next
_FAINT = 25.0  # dB below the loud parts, which is no longer speech
_FEWEST = 15  # frames with a voice in them
_SMOOTH = 3  # frames on each side

# In semitones. Chosen with recordings of the same words said plainly, as a question and with excitement.
_RISE = 3.0
_SLIP = 12.0  # more than an octave is a mistake in finding the pitch
_WORDS_TO_RISE = 3  # a short "Okay" rises without asking anything
_USUAL_AFTER, _REMEMBERED = 5, 40  # sentences
_HIGHER, _LOUDER = 2.5, 2.5  # semitones and dB above the usual
_SHOUTED = 3.5  # dB above the usual, where a rise is excitement and not a question


class Sound(NamedTuple):
    rise: float  # semitones at the very end, above both the sentence as a whole and what came just before
    height: float  # of its high parts, in semitones above 100 Hz
    loudness: float  # of its loud parts, in dB


class Voice:
    def __init__(self) -> None:
        self._recent: deque[Sound] = deque(maxlen=_REMEMBERED)

    def mark(self, sentence: str, mark: str, speech: np.ndarray, sample_rate: int) -> str:
        """The mark to end it with. The words decide first, and the voice only where they leave it open."""
        sound = measure(speech, sample_rate)
        usual = np.median(self._recent, axis=0) if len(self._recent) >= _USUAL_AFTER else None
        if sound:
            self._recent.append(sound)
        if mark == "?" or is_question(sentence):
            return "?"
        if sound is None:
            return mark
        higher, louder = (sound.height - usual[1], sound.loudness - usual[2]) if usual is not None else (0.0, 0.0)
        if _RISE <= sound.rise <= _SLIP and louder < _SHOUTED and len(sentence.split()) >= _WORDS_TO_RISE:
            return "?"
        if higher >= _HIGHER and louder >= _LOUDER:
            return "!"
        return mark if usual is None else "."


def measure(speech: np.ndarray, sample_rate: int) -> Sound | None:
    """None if there is too little voice to tell, as in a whisper."""
    speech = speech[-int(_LONGEST * sample_rate):]
    pitch, level = _track(speech, sample_rate)
    if not pitch.size:
        return None
    voiced = ~np.isnan(pitch) & (level > np.percentile(level, 95) - _FAINT)
    if voiced.sum() < _FEWEST:
        return None
    times = np.flatnonzero(voiced) * _HOP
    tones, level = 12 * np.log2(pitch[voiced] / 100), level[voiced]
    padded = np.pad(tones, _SMOOTH, constant_values=np.nan)
    tones = np.nanmedian(np.lib.stride_tricks.sliding_window_view(padded, 2 * _SMOOTH + 1), axis=1)
    end = tones[times > times[-1] - _TAIL]
    before = tones[(times <= times[-1] - _TAIL) & (times > times[-1] - 3 * _TAIL)]
    rise = np.median(end) - max(np.median(tones), before.min() if before.size else -np.inf)
    return Sound(float(rise), float(np.percentile(tones, 90)), float(np.percentile(level, 90)))


def _track(speech: np.ndarray, sample_rate: int) -> tuple[np.ndarray, np.ndarray]:
    """Pitch in Hz, or nan where there is none, and loudness in dB, for every hop."""
    size, hop = int(_FRAME * sample_rate), int(_HOP * sample_rate)
    if speech.size < size:
        return np.zeros(0), np.zeros(0)
    frames = np.lib.stride_tricks.sliding_window_view(speech, size)[::hop]
    frames = frames - frames.mean(axis=1, keepdims=True)
    level = 20 * np.log10(np.sqrt(np.square(frames).mean(axis=1)) + 1e-9)
    window = np.hanning(size)
    alike = _autocorrelation(frames * window) / _autocorrelation(window[None])
    shortest, longest = sample_rate // _HIGHEST, sample_rate // _LOWEST
    alike = alike[:, shortest - 1:longest + 1]
    middle = alike[:, 1:-1]
    best = middle.max(axis=1, keepdims=True)
    peaks = (middle >= alike[:, :-2]) & (middle > alike[:, 2:]) & (middle > 0.88 * best)
    found = peaks.any(axis=1) & (best[:, 0] > _VOICED)
    return np.where(found, sample_rate / (shortest + peaks.argmax(axis=1)), np.nan), level


def _autocorrelation(frames: np.ndarray) -> np.ndarray:
    size = frames.shape[1]
    result = np.fft.irfft(np.abs(np.fft.rfft(frames, 2 * size)) ** 2)[:, :size]
    return result / np.maximum(result[:, :1], 1e-9)
