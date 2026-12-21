"""Loads the Whisper model on an NVIDIA GPU when that works, otherwise on the CPU."""
import logging

import ctranslate2

from ..config import CPU_MODEL, CPU_REVISION, CPU_THREADS, PINNED_MODEL, PINNED_REVISION
from ..desktop.model import Loaded, Report, Setup, customised, load
from ..settings import chosen
from .cuda import enable_cuda
from .paths import MODELS_DIR

log = logging.getLogger(__name__)

_GPU = Setup("cuda", "int8_float16", PINNED_MODEL, PINNED_REVISION)
_CPU = Setup("cpu", "int8", CPU_MODEL, CPU_REVISION)


def load_model(report: Report) -> Loaded:
    device = chosen("device")
    gpu_failed = False
    if device != "cpu" and ctranslate2.get_cuda_device_count() > 0:
        try:
            enable_cuda(lambda done, total: report("NVIDIA libraries", done, total))
            setup = customised(_GPU, chosen("compute"))
            return Loaded(load(setup, MODELS_DIR, CPU_THREADS, report), gpu_failed)
        except Exception:  # an old GPU or driver, too little memory, no network
            log.exception("the GPU cannot be used; using the CPU")
            gpu_failed = True
    compute = chosen("compute") if device == "cpu" else None  # it was meant for the GPU
    return Loaded(load(customised(_CPU, compute), MODELS_DIR, CPU_THREADS, report), gpu_failed)
