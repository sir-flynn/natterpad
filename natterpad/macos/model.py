"""Loads the Whisper model on the CPU, as faster-whisper cannot use a Mac's GPU."""
import logging
import os
import subprocess

from ..desktop.model import Loaded, Report, Setup, customised, load
from ..settings import chosen
from .paths import MODELS_DIR

log = logging.getLogger(__name__)

# The largest model that kept up with speech on an M1. float32 was as fast as int8 there.
_CPU = Setup("cpu", "float32", "Systran/faster-whisper-base.en", "3d3d5dee26484f91867d81cb899cfcf72b96be6c")


def load_model(report: Report) -> Loaded:
    if chosen("device") == "cuda":
        log.warning("there is no CUDA on a Mac; using the CPU")
    return Loaded(load(customised(_CPU, chosen("compute")), MODELS_DIR, _threads(), report), gpu_failed=False)


def _threads() -> int:
    """One for each fast core. The slow ones would hold the rest up."""
    result = subprocess.run(["/usr/sbin/sysctl", "-n", "hw.perflevel0.physicalcpu"], capture_output=True, text=True)
    cores = int(result.stdout) if result.stdout.strip().isdigit() else (os.cpu_count() or 4) // 2
    return min(8, max(1, cores))
