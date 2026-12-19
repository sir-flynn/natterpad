"""Checks an installed copy without a keypad: libraries, watching keys, and a transcription."""
import logging
import re
import time
import wave
from collections.abc import Callable

import numpy as np
import sounddevice as sd

from ..config import SAMPLE_RATE
from ..transcriber import Transcriber
from .model import Loaded, Report

log = logging.getLogger(__name__)


def check_installation(wav: str, expected: str, start_keys: Callable[[], None],
                       load_model: Callable[[Report], Loaded]) -> int:
    """Returns the process exit code. The log says what passed."""
    try:
        start_keys()
        log.info("self-test: keys are watched, %d audio devices", len(sd.query_devices()))
        transcriber = Transcriber(load_model(_log_download).model)
        audio = _read_wav(wav)
        checks = {"live": lambda: transcriber.extend(audio, 0.0, final=True)[0],
                  "review": lambda: transcriber.review(audio).text}
        for name, transcribe in checks.items():
            started = time.monotonic()
            text = transcribe()
            log.info("self-test: %s transcription took %.1fs for %.1fs of speech", name,
                     time.monotonic() - started, len(audio) / SAMPLE_RATE)
            if _words(text) != _words(expected):
                log.error("self-test: the %s transcription does not match", name)
                return 1
    except Exception:
        log.exception("self-test failed")
        return 1
    log.info("self-test passed")
    return 0


def _read_wav(path: str) -> np.ndarray:
    with wave.open(path) as file:
        if (file.getframerate(), file.getnchannels(), file.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            raise ValueError("the WAV file must be 16 kHz mono 16-bit")
        return np.frombuffer(file.readframes(file.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def _log_download(what: str, done: int, total: int) -> None:
    if done == total:
        log.info("self-test: downloaded %s (%d MB)", what, total // 1_000_000)
