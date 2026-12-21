"""Loads the Whisper model on an NVIDIA GPU if there is one, otherwise on the CPU."""
import logging

import ctranslate2
from faster_whisper import WhisperModel

from ..config import CPU_MODEL, CPU_REVISION, CPU_THREADS, PINNED_MODEL, PINNED_REVISION
from ..settings import chosen

log = logging.getLogger(__name__)

_REVISIONS = {PINNED_MODEL: PINNED_REVISION, CPU_MODEL: CPU_REVISION}


def load_model() -> WhisperModel:
    """Load from the local cache, and download only when the model is not there yet."""
    gpu = _use_gpu()
    device = "cuda" if gpu else "cpu"
    name = chosen("model") or (PINNED_MODEL if gpu else CPU_MODEL)
    wanted = chosen("compute") if gpu or chosen("device") == "cpu" else None  # otherwise it was meant for a GPU
    compute = wanted or ("int8_float16" if gpu else "int8")
    log.info("loading whisper %s on %s (%s)", name, device, compute)
    options = {"device": device, "compute_type": compute, "cpu_threads": CPU_THREADS, "revision": _REVISIONS.get(name)}
    try:
        return WhisperModel(name, local_files_only=True, **options)
    except (OSError, RuntimeError) as err:
        if isinstance(err, RuntimeError) and "model.bin" not in str(err):
            raise  # a GPU problem, which a download cannot fix
        log.info("no usable local copy of the model; downloading it (%s)", err)
        return WhisperModel(name, **options)


def _use_gpu() -> bool:
    """Choosing cuda insists on the GPU: without one, loading fails and the service tries again."""
    if device := chosen("device"):
        return device == "cuda"
    if ctranslate2.get_cuda_device_count() > 0:
        return True
    log.warning("no NVIDIA GPU with a working driver was found; using the CPU")
    return False
