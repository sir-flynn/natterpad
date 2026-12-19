"""Downloads, checks and swaps in a new version of the app."""
import contextlib
import ctypes
import os
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Callable, Iterator
from functools import partial
from pathlib import Path

from ..updates.download import save, verify
from ..updates.errors import UpdateError
from ..updates.manifest import Release, notes_url
from .control import start
from .paths import app_bundle

_PREFIX = ".natterpad-update-"
_RENAME_SWAP = 2  # from sys/stdio.h
_PROGRAM = "Contents/MacOS/Natterpad"
_FIRST_RUN_SECONDS = 180  # macOS looks through a new program before it first runs


@contextlib.contextmanager
def prepare(quit_app: Callable[[], None], release: Release,
            between: Callable[[], None]) -> Iterator[Callable[[], None]]:
    """The download has no name on the disk, so no other program can swap it between checking and unpacking."""
    bundle = app_bundle()
    by_hand = f"macOS didn't let Natterpad replace itself. Download it from {notes_url(release.version)}"
    try:
        folder = tempfile.mkdtemp(prefix=_PREFIX, dir=bundle.parent)  # only this user can open it
    except OSError:
        raise UpdateError(by_hand) from None
    try:
        with tempfile.TemporaryFile(dir=folder) as archive:
            save(release.installers["mac"], archive, between)
            verify(release.installers["mac"], archive)
            with tarfile.open(fileobj=archive, mode="r:xz") as files:
                files.extractall(folder, filter="data")
        new = Path(folder, "Natterpad.app")
        _check_it_runs(new, str(release.version))
        yield partial(_replace, bundle, new, by_hand, quit_app)
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _check_it_runs(app: Path, version: str) -> None:
    """Before the old version is touched."""
    try:
        result = subprocess.run([app / _PROGRAM, "--version"], capture_output=True, text=True,
                                stdin=subprocess.DEVNULL, timeout=_FIRST_RUN_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        raise UpdateError("The new version doesn't run on this Mac.") from None
    if result.stdout.strip() != version:
        raise UpdateError("The new version doesn't run on this Mac.")


def _replace(bundle: Path, new: Path, by_hand: str, quit_app: Callable[[], None]) -> None:
    try:
        _swap(new, bundle)
    except OSError:
        raise UpdateError(by_hand) from None
    try:
        start("--restarted")
    except OSError:
        _swap(new, bundle)
        raise UpdateError(by_hand) from None
    shutil.rmtree(new.parent, ignore_errors=True)
    quit_app()


def _swap(one: Path, other: Path) -> None:
    """Both at once, so there is no moment without an app."""
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.renamex_np(os.fsencode(one), os.fsencode(other), _RENAME_SWAP):
        raise OSError(ctypes.get_errno(), "the two could not be swapped")


def clean_up() -> None:
    """Whatever an interrupted update left behind."""
    for folder in app_bundle().parent.glob(f"{_PREFIX}*"):
        shutil.rmtree(folder, ignore_errors=True)
