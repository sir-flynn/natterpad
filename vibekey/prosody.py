"""Pitch and loudness of one clause, used to choose . ? or !."""
import numpy as np

_FRAME_S = 0.03
_HOP_S = 0.01
_MIN_HZ = 75.0
_MAX_HZ = 400.0


def clause_mark(audio: np.ndarray, sample_rate: int, start: float, end: float) -> str:
    """'.' unless the end of the clause rises (question) or jumps in pitch and loudness."""
    if end <= start:
        return "."
    lo = int(max(0.0, start) * sample_rate)
    hi = int(min(len(audio), max(end, start) * sample_rate))
    clause = audio[lo:hi]
    if clause.size < int(sample_rate * 0.2):
        return "."
    pitches = _pitch_track(clause, sample_rate)
    if pitches.size < 5:
        return "."
    tail_n = max(3, pitches.size // 4)
    body = pitches[:-tail_n]
    tail = pitches[-tail_n:]
    if body.size < 2:
        return "."
    body_med = float(np.median(body))
    tail_med = float(np.median(tail))
    if body_med <= 0:
        return "."
    tail_audio = clause[-int(sample_rate * 0.18):]
    body_audio = clause[:-len(tail_audio)] if len(tail_audio) < len(clause) else clause
    loud = _rms(tail_audio) > _rms(body_audio) * 1.8 and tail_med > body_med * 1.28
    if loud:
        return "!"
    if tail_med > body_med * 1.15 and tail_med - body_med > 22:
        return "?"
    return "."


def laugh_span(audio: np.ndarray, sample_rate: int, start: float, end: float, limit: float) -> float:
    """Extend a laugh through the voiced sound that follows it, stopping at a short silence."""
    limit = min(limit, start + 2.0, len(audio) / sample_rate)
    if limit <= start:
        return end
    frame = max(1, int(sample_rate * 0.02))
    chunk = audio[int(start * sample_rate):int(limit * sample_rate)]
    if chunk.size < frame:
        return end
    loud = []
    for offset in range(0, chunk.size - frame + 1, frame):
        loud.append(_rms(chunk[offset:offset + frame]))
    peak = max(loud[:max(1, int(0.25 / 0.02))], default=0.0)
    if peak < 0.01:
        return end
    threshold = peak * 0.28
    last_voiced = 0
    quiet = 0
    for index, level in enumerate(loud):
        if level >= threshold:
            last_voiced = index
            quiet = 0
        else:
            quiet += 1
            if quiet >= 7:
                break
    return max(end, min(limit, start + (last_voiced + 1) * 0.02))


def _pitch_track(samples: np.ndarray, sample_rate: int) -> np.ndarray:
    frame = int(sample_rate * _FRAME_S)
    hop = int(sample_rate * _HOP_S)
    min_lag = int(sample_rate / _MAX_HZ)
    max_lag = int(sample_rate / _MIN_HZ)
    if samples.size < frame or max_lag <= min_lag:
        return np.zeros(0, dtype=np.float32)
    window = np.hanning(frame).astype(np.float32)
    pitches: list[float] = []
    for offset in range(0, samples.size - frame, hop):
        chunk = samples[offset:offset + frame].astype(np.float32)
        chunk = chunk - float(chunk.mean())
        if _rms(chunk) < 0.008:
            continue
        chunk = chunk * window
        spectrum = np.fft.rfft(chunk, n=frame * 2)
        corr = np.fft.irfft(spectrum * np.conjugate(spectrum))
        corr = corr[:max_lag]
        if corr[0] <= 1e-8:
            continue
        corr = corr / corr[0]
        lag = int(np.argmax(corr[min_lag:max_lag])) + min_lag
        if corr[lag] < 0.45:
            continue
        pitches.append(sample_rate / lag)
    return np.asarray(pitches, dtype=np.float32)


def _rms(samples: np.ndarray) -> float:
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
