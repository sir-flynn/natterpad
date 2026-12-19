"""Checks an installed copy without a keypad: libraries, keyboard hook, and a transcription."""
import logging
import re
import time
import wave

import numpy as np
import sounddevice as sd

from ..config import SAMPLE_RATE
from ..settings import keys
from ..transcriber import Transcriber
from .key_filter import KeyFilter
from .keyboard_hook import KeyboardHook
from .model import load_model

log = logging.getLogger(__name__)


def run_self_test(wav: str, expected: str) -> int:
    """Returns the process exit code. The log says what passed."""
    try:
        KeyboardHook(KeyFilter(lambda _action: None, *keys())).start()
        log.info("self-test: keyboard hook installed, %d audio devices", len(sd.query_devices()))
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
