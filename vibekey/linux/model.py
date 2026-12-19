"""Loads the Whisper model, by default on an NVIDIA GPU."""
import logging

from faster_whisper import WhisperModel

from ..config import PINNED_MODEL, PINNED_REVISION
from ..settings import chosen

log = logging.getLogger(__name__)


def load_model() -> WhisperModel:
    """Load from the local cache, and download only when the model is not there yet."""
    name = chosen("model") or PINNED_MODEL
    device = chosen("device") or "cuda"
    compute = chosen("compute") or ("int8" if device == "cpu" else "int8_float16")
    log.info("loading whisper %s on %s (%s)", name, device, compute)
    options = {"device": device, "compute_type": compute, "revision": PINNED_REVISION if name == PINNED_MODEL else None}
    try:
        return WhisperModel(name, local_files_only=True, **options)
    except (OSError, RuntimeError) as err:
        if isinstance(err, RuntimeError) and "model.bin" not in str(err):
            raise  # a GPU problem, which a download cannot fix
        log.info("no usable local copy of the model; downloading it (%s)", err)
        return WhisperModel(name, **options)
