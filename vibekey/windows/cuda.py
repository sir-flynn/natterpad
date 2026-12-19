"""Fetches NVIDIA's CUDA libraries the first time a supported GPU is found.

They are larger than everything else together and useless without an NVIDIA GPU, so
the installer leaves them out. Each file is checked against a pinned SHA-256.
"""
import hashlib
import logging
import os
import shutil
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from .paths import CUDA_DIR

log = logging.getLogger(__name__)

Report = Callable[[int, int], None]  # bytes done, bytes in total
_CHUNK = 1 << 20
_TIMEOUT_SECONDS = 60


class Wheel(NamedTuple):
    url: str
    sha256: str
    size: int


# cuDNN must match the cudnn64_9.dll inside the ctranslate2 wheel.
_WHEELS = (
    Wheel("https://files.pythonhosted.org/packages/20/e2/fc9a0e985249d873150276d5afb02e39a66817fedbf1a385724393e505ed/"
          "nvidia_cublas_cu12-12.9.2.10-py3-none-win_amd64.whl",
          "623f43027d40d44ceadf0043f002bd25cf353e8f13ce90b9a87057019f560661", 553_162_896),
    Wheel("https://files.pythonhosted.org/packages/3d/90/0bd6e586701b3a890fd38aa71c387dab4883d619d6e5ad912ccbd05bfd67/"
          "nvidia_cudnn_cu12-9.10.2.21-py3-none-win_amd64.whl",
          "c6288de7d63e6cf62988f0923f96dc339cea362decb1bf5b3141883392a7d65e", 692_992_268),
)
_LIBRARIES = CUDA_DIR / "cublas-12.9.2.10-cudnn-9.10.2.21"


def enable_cuda(report: Report) -> None:
    """Make the libraries loadable by CTranslate2, downloading them if needed."""
    if not _LIBRARIES.is_dir():
        install(_WHEELS, _LIBRARIES, report)
    os.environ["PATH"] = f"{_LIBRARIES}{os.pathsep}{os.environ['PATH']}"


def install(wheels: tuple[Wheel, ...], target: Path, report: Report) -> None:
    """Unpack the DLLs into target, which appears only once everything is complete."""
    log.info("downloading the CUDA libraries")
    shutil.rmtree(target.parent, ignore_errors=True)  # older versions and interrupted downloads
    partial = target.parent / "partial"
    partial.mkdir(parents=True)
    total = sum(wheel.size for wheel in wheels)
    done = 0
    for wheel in wheels:
        archive = partial / "download.whl"
        _download(wheel, archive, lambda count, before=done: report(before + count, total))
        _unpack(archive, partial)
        archive.unlink()
        done += wheel.size
    partial.rename(target)


def _download(wheel: Wheel, archive: Path, progress: Callable[[int], None]) -> None:
    digest = hashlib.sha256()
    count = 0
    with urllib.request.urlopen(wheel.url, timeout=_TIMEOUT_SECONDS) as response, archive.open("wb") as file:
        while chunk := response.read(_CHUNK):
            digest.update(chunk)
            file.write(chunk)
            count += len(chunk)
            progress(count)
    if digest.hexdigest() != wheel.sha256:
        raise RuntimeError(f"{archive.name} does not match its pinned checksum")


def _unpack(archive: Path, folder: Path) -> None:
    with zipfile.ZipFile(archive) as wheel:
        for member in wheel.infolist():
            name = PurePosixPath(member.filename).name
            if name.lower().endswith(".dll"):
                with wheel.open(member) as source, (folder / name).open("wb") as target:
                    shutil.copyfileobj(source, target, _CHUNK)
