"""Downloads a Whisper model with progress, loads it and warms it up."""
import io
import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NamedTuple

import numpy as np
from faster_whisper import WhisperModel
from faster_whisper.utils import _MODELS as MODEL_REPOS
from huggingface_hub import snapshot_download
from huggingface_hub.errors import LocalEntryNotFoundError
from tqdm import tqdm

from ..config import PINNED_MODEL, SAMPLE_RATE, WHISPER_LANGUAGE
from ..settings import chosen

log = logging.getLogger(__name__)

Report = Callable[[str, int, int], None]  # what is downloading, bytes done, bytes in total
_FILES = ["config.json", "preprocessor_config.json", "model.bin", "tokenizer.json", "vocabulary.*"]


@dataclass(frozen=True)
class Setup:
    device: str
    compute: str
    repo: str
    revision: str | None


class Loaded(NamedTuple):
    model: WhisperModel
    gpu_failed: bool


def customised(setup: Setup, compute: str | None) -> Setup:
    """Apply the user's choice of compute type, and of model."""
    if compute:
        setup = replace(setup, compute=compute)
    if name := chosen("model"):
        setup = replace(setup, repo=MODEL_REPOS.get(name, name), revision=None)
    return setup


def load(setup: Setup, folder: Path, cpu_threads: int, report: Report) -> WhisperModel:
    """Load a model from folder, after downloading it there if need be."""
    path = _fetch(setup, folder, report)
    log.info("loading %s on %s (%s)", setup.repo, setup.device, setup.compute)
    model = WhisperModel(path, device=setup.device, compute_type=setup.compute, cpu_threads=cpu_threads)
    _warm_up(model)
    return model


def _fetch(setup: Setup, models: Path, report: Report) -> str:
    """The model's folder. The network is used only when the model is not there yet."""
    options = {"revision": setup.revision, "cache_dir": models, "allow_patterns": _FILES}
    try:
        folder = snapshot_download(setup.repo, local_files_only=True, **options)
        if _complete(Path(folder), setup):
            return folder
        log.info("the last download did not finish")
    except LocalEntryNotFoundError:
        pass
    log.info("downloading %s", setup.repo)
    bar = _progress_bar(lambda done, total: report("speech model", done, total))
    return snapshot_download(setup.repo, tqdm_class=bar, **options)


def _complete(folder: Path, setup: Setup) -> bool:
    """Without its tokenizer, faster-whisper would fetch one that is not pinned."""
    optional = [] if setup.repo == PINNED_MODEL else ["preprocessor_config.json"]  # only some models have it
    if setup.revision is None:
        optional.append("tokenizer.json")
    return all(any(folder.glob(name)) for name in _FILES if name not in optional)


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
