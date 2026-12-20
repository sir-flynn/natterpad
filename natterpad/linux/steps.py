"""What updating and going back both do in Natterpad's folder."""
import contextlib
import shutil
import subprocess
from pathlib import Path

from ..updates.errors import UpdateError
from .signals import held_back

_UV_PLACES = (Path.home() / ".local/bin/uv", Path.home() / ".cargo/bin/uv")


def find_uv() -> str:
    found = shutil.which("uv") or next((str(path) for path in _UV_PLACES if path.is_file()), None)
    if not found:
        raise UpdateError("uv wasn't found. See https://docs.astral.sh/uv/ to install it.")
    return found


def run(folder: Path, *command: str, own_session: bool = False) -> None:
    """In a session of its own, a program doesn't get the terminal's Ctrl+C, but can't ask for a password either."""
    name = Path(command[0]).name
    process = None
    try:
        with held_back():  # or a program that has only just started would be left running
            process = subprocess.Popen(command, cwd=folder, start_new_session=own_session)
        code = process.wait()
    except OSError as err:
        raise UpdateError(f"{name} could not be run: {err.strerror}") from None
    except BaseException:
        if process:
            process.kill()
            process.wait()
        raise
    if code:
        raise UpdateError(f"{name} failed")


def forget_compiled(folder: Path) -> None:
    """Python goes by a file's size and second, which two versions of a file can share."""
    for cache in (folder / "natterpad").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def say(text: str) -> None:
    """The terminal may be gone, which must not stop things being put back."""
    with contextlib.suppress(OSError):
        print(text, flush=True)
