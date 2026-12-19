"""Loads the Whisper model on an NVIDIA GPU when that works, otherwise on the CPU."""
import logging
import os

import ctranslate2

from ..config import PINNED_MODEL, PINNED_REVISION
from ..desktop.model import Loaded, Report, Setup, customised, load
from ..settings import chosen
from .cuda import enable_cuda
from .paths import MODELS_DIR

log = logging.getLogger(__name__)

_CPU_THREADS = min(8, max(4, (os.cpu_count() or 4) // 2))  # more than CTranslate2 uses by default
_GPU = Setup("cuda", "int8_float16", PINNED_MODEL, PINNED_REVISION)
# The GPU's model is too slow on most processors for words to appear while you talk.
_CPU = Setup("cpu", "int8", "Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f")


def load_model(report: Report) -> Loaded:
    device = chosen("device")
    gpu_failed = False
    if device != "cpu" and ctranslate2.get_cuda_device_count() > 0:
        try:
            enable_cuda(lambda done, total: report("NVIDIA libraries", done, total))
            setup = customised(_GPU, chosen("compute"))
            return Loaded(load(setup, MODELS_DIR, _CPU_THREADS, report), gpu_failed)
        except Exception:  # an old GPU or driver, too little memory, no network
            log.exception("the GPU cannot be used; using the CPU")
            gpu_failed = True
    compute = chosen("compute") if device == "cpu" else None  # it was meant for the GPU
    return Loaded(load(customised(_CPU, compute), MODELS_DIR, _CPU_THREADS, report), gpu_failed)
