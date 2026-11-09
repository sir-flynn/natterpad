"""Local speech-to-text with faster-whisper (model stays loaded for low latency)."""
import logging
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

from .config import WHISPER_COMPUTE, WHISPER_DEVICE, WHISPER_LANGUAGE, WHISPER_MODEL

log = logging.getLogger(__name__)


def _load_wav(path: Path) -> np.ndarray:
    """Mono s16 16 kHz WAV -> float32 samples (avoids PyAV decoding)."""
    with wave.open(str(path), "rb") as wav:
        frames = wav.readframes(wav.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


class Transcriber:
    def __init__(self) -> None:
        log.info("loading whisper %s on %s (%s)", WHISPER_MODEL, WHISPER_DEVICE, WHISPER_COMPUTE)
        self._model = WhisperModel(WHISPER_MODEL, device=WHISPER_DEVICE, compute_type=WHISPER_COMPUTE)

    def transcribe(self, wav: Path) -> str:
        segments, _ = self._model.transcribe(
            _load_wav(wav), language=WHISPER_LANGUAGE, vad_filter=True, beam_size=5,
        )
        return " ".join(s.text.strip() for s in segments).strip()
