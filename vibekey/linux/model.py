"""Loads the Whisper model, by default on an NVIDIA GPU."""
import logging

from faster_whisper import WhisperModel

from ..config import PINNED_MODEL, PINNED_REVISION
from ..settings import chosen

log = logging.getLogger(__name__)

_MODEL = chosen("model") or PINNED_MODEL
_REVISION = PINNED_REVISION if _MODEL == PINNED_MODEL else None
_DEVICE = chosen("device") or "cuda"
_COMPUTE = chosen("compute") or ("int8" if _DEVICE == "cpu" else "int8_float16")


def load_model() -> WhisperModel:
    """Load from the local cache, and download only when the model is not there yet."""
    log.info("loading whisper %s on %s (%s)", _MODEL, _DEVICE, _COMPUTE)
    options = {"device": _DEVICE, "compute_type": _COMPUTE, "revision": _REVISION}
    try:
        return WhisperModel(_MODEL, local_files_only=True, **options)
    except (OSError, RuntimeError) as err:
        if isinstance(err, RuntimeError) and "model.bin" not in str(err):
            raise  # a GPU problem, which a download cannot fix
        log.info("no usable local copy of the model; downloading it (%s)", err)
        return WhisperModel(_MODEL, **options)
