"""How long a laugh continues in the recording."""
import numpy as np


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


def _rms(samples: np.ndarray) -> float:
    if samples.size == 0:
        return 0.0
    return float(np.sqrt(np.mean(np.square(samples, dtype=np.float64))))
