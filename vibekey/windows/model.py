"""Loads the Whisper model on an NVIDIA GPU when that works, otherwise on the CPU."""
import io
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass

import ctranslate2
import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.utils import _MODELS as MODEL_REPOS
from huggingface_hub import snapshot_download
from huggingface_hub.errors import LocalEntryNotFoundError
from tqdm import tqdm

from ..config import PINNED_MODEL, PINNED_REVISION, SAMPLE_RATE, WHISPER_LANGUAGE
from .cuda import enable_cuda
from .paths import MODELS_DIR

log = logging.getLogger(__name__)

Report = Callable[[str, int, int], None]  # what is downloading, bytes done, bytes in total
_CPU_THREADS = min(8, max(4, (os.cpu_count() or 4) // 2))  # more than CTranslate2 uses by default
_FILES = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]


@dataclass(frozen=True)
class Setup:
    device: str
    compute: str
    repo: str
    revision: str | None


_GPU = Setup("cuda", "int8_float16", PINNED_MODEL, PINNED_REVISION)
# The GPU's model is too slow on most processors for words to appear while you talk.
_CPU = Setup("cpu", "int8", "Systran/faster-whisper-small.en", "d1d751a5f8271d482d14ca55d9e2deeebbae577f")


def load_model(report: Report) -> WhisperModel:
    device = os.environ.get("VIBEKEY_DEVICE", "auto")
    if device != "cpu" and ctranslate2.get_cuda_device_count() > 0:
        try:
            enable_cuda(lambda done, total: report("NVIDIA libraries", done, total))
            return _load(_customised(_GPU), report)
        except Exception:  # an old GPU or driver, too little memory, no network
            log.exception("the GPU cannot be used; using the CPU")
    return _load(_customised(_CPU), report)


def _customised(setup: Setup) -> Setup:
    """Apply VIBEKEY_MODEL and VIBEKEY_COMPUTE, which mean the same as on Linux."""
    name = os.environ.get("VIBEKEY_MODEL")
    return Setup(
        device=setup.device,
        compute=os.environ.get("VIBEKEY_COMPUTE", setup.compute),
        repo=MODEL_REPOS.get(name, name) if name else setup.repo,
        revision=None if name else setup.revision,
    )


def _load(setup: Setup, report: Report) -> WhisperModel:
    folder = _fetch(setup, report)
    log.info("loading %s on %s (%s)", setup.repo, setup.device, setup.compute)
    model = WhisperModel(folder, device=setup.device, compute_type=setup.compute, cpu_threads=_CPU_THREADS)
    _warm_up(model)
    return model


def _fetch(setup: Setup, report: Report) -> str:
    """The model's folder. The network is used only when the model is not there yet."""
    options = {"revision": setup.revision, "cache_dir": MODELS_DIR, "allow_patterns": _FILES}
    try:
        return snapshot_download(setup.repo, local_files_only=True, **options)
    except LocalEntryNotFoundError:
        log.info("downloading %s", setup.repo)
        bar = _progress_bar(lambda done, total: report("speech model", done, total))
        return snapshot_download(setup.repo, tqdm_class=bar, **options)


def _progress_bar(report: Callable[[int, int], None]) -> type[tqdm]:
    """A tqdm bar that reports the bytes written instead of drawing itself."""
    class Bar(tqdm):
        def __init__(self, *args, **kwargs) -> None:
            self._written = kwargs.get("desc", "").startswith("Reconstruct")
            super().__init__(*args, **{**kwargs, "file": io.StringIO(), "disable": False})

        def display(self, *_args, **_kwargs) -> None:
            if self._written and self.total:
                report(int(self.n), int(self.total))

    return Bar


def _warm_up(model: WhisperModel) -> None:
    """Load the rest now: GPU libraries fail only on first use, and the first phrase would lag."""
    silence = np.zeros(SAMPLE_RATE, dtype=np.float32)
    for vad in (True, False):
        segments, _ = model.transcribe(silence, language=WHISPER_LANGUAGE, vad_filter=vad, beam_size=1)
        list(segments)
