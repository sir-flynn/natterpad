"""Downloads, checks and runs the installer of a new version."""
import contextlib
import ctypes
import msvcrt
import os
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

from ..updates.download import save, verify
from ..updates.errors import UpdateError
from ..updates.manifest import Release
from .environment import fresh_environment
from .paths import UPDATES_DIR
from .winapi import FILE_SHARE_READ, GENERIC_READ, INVALID_HANDLE_VALUE, OPEN_EXISTING, kernel32

# With suppressed messages, an install that meets a problem stops and is undone, rather than offering to skip a file.
OPTIONS = ("/SILENT", "/SUPPRESSMSGBOXES", "/NOCANCEL", "/NORESTART", "/CURRENTUSER", "/RELAUNCH=yes")


@contextlib.contextmanager
def prepare(release: Release, between: Callable[[], None]) -> Iterator[Callable[[], None]]:
    """The installer stays open from before it is checked until it runs, and Windows lets nobody change it meanwhile."""
    installer = release.installers["windows"]
    UPDATES_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=UPDATES_DIR, ignore_cleanup_errors=True) as folder:
        path = Path(folder, f"Natterpad-Setup-{release.version}.exe")
        with path.open("xb") as file:
            save(installer, file, between)
        with open_locked(path) as file:
            verify(installer, file)
            yield lambda: _run(path)


def open_locked(path: Path) -> BinaryIO:
    """Open for reading. Until it is closed, no program can write to it, delete it, rename it or move its folder."""
    handle = kernel32.CreateFileW(str(path), GENERIC_READ, FILE_SHARE_READ, None, OPEN_EXISTING, 0, None)
    if handle in (None, INVALID_HANDLE_VALUE):
        raise ctypes.WinError(ctypes.get_last_error())
    return os.fdopen(msvcrt.open_osfhandle(handle, os.O_RDONLY), "rb")


def _run(installer: Path) -> None:
    """The installer stops this process, and starts the new version when it is done, or the old one if it fails."""
    code = subprocess.run([str(installer), *OPTIONS], cwd=installer.parent, env=fresh_environment()).returncode
    raise UpdateError(f"The installer stopped with code {code}.")


def clean_up() -> None:
    """The last update's installer can't delete itself."""
    shutil.rmtree(UPDATES_DIR, ignore_errors=True)
