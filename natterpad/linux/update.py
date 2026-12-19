"""`natterpad update` on Linux: moves the git folder to the newest release, and back again if that fails."""
import contextlib
import shutil
import signal
import subprocess
from pathlib import Path

from ..updates.errors import UpdateError
from ..updates.manifest import Release, notes_url
from ..updates.releases import find_newer
from ..version import CURRENT, VERSION
from . import service
from .checkout import Checkout
from .instance import claim_instance
from .quiet import quiet

_FOLDER = Path(__file__).resolve().parents[2]
_PYTHON = _FOLDER / ".venv/bin/python"
_INSTALLED = ("install.sh", "deploy", "gnome")  # what install.sh copies out of this folder
_UV_PLACES = (Path.home() / ".local/bin/uv", Path.home() / ".cargo/bin/uv")


def update() -> None:
    for ending in (signal.SIGTERM, signal.SIGHUP):  # closing the terminal also has to put things back
        signal.signal(ending, signal.default_int_handler)
    with claim_instance("natterpad-update", "Another update is running."):
        _update(Checkout(_FOLDER), _find_uv())


def _update(checkout: Checkout, uv: str) -> None:
    if checkout.unfinished():
        _say("The last update was interrupted, so the version before it is put back first.")
        with quiet():
            _go_back(checkout, uv)
        raise UpdateError("That is done. Run natterpad update again to update.")
    checkout.check()
    release = find_newer()
    if release is None:
        _say(f"Natterpad {VERSION} is the newest version.")
        return
    _say(f"Updating Natterpad {CURRENT} to {release.version}. What's new: {notes_url(release.version)}")
    _say("Dictation is paused until this is done.")
    with quiet():
        checkout.fetch(release)
        try:
            checkout.move_to(release)
            _forget_compiled()
            _use(checkout, uv, release)
        except (Exception, KeyboardInterrupt) as err:
            _say(f"The update failed: {str(err) or 'it was interrupted'}\nGoing back to {CURRENT}.")
            _go_back(checkout, uv)
            raise UpdateError(f"The update was undone, so you still have Natterpad {CURRENT}.") from err
        checkout.finish()
    _say(f"Natterpad is now {release.version}.")


def _use(checkout: Checkout, uv: str, release: Release) -> None:
    version = str(release.version)
    _run(uv, "sync", "--locked")
    found = subprocess.run([_PYTHON, "-m", "natterpad.cli", "--version"], cwd=_FOLDER, capture_output=True, text=True)
    if found.stdout.strip() != version:
        raise UpdateError("the new version doesn't run")
    if not service.is_installed(_FOLDER):
        _say("Natterpad isn't installed as a service from this folder, so restart it yourself.")
        return
    if checkout.changed(*_INSTALLED):
        _say("This version changes what install.sh sets up, so it runs again. It may ask for your password.")
        _run("./install.sh")
    if service.is_running():
        _say("Waiting for the new version to be ready. If it has a new speech model, that is downloaded now.")
        service.restart()
        if not service.starts(version):
            raise UpdateError("the new version didn't start. See: journalctl --user -u natterpad")


def _go_back(checkout: Checkout, uv: str) -> None:
    """Also used for an update that was cut short, where any of the steps may have been done."""
    try:
        reinstall = checkout.changed(*_INSTALLED) and service.is_installed(_FOLDER)
        checkout.go_back()
        _forget_compiled()
        _run(uv, "sync", "--locked")
        if reinstall:
            _run("./install.sh")
        if service.is_installed(_FOLDER) and service.is_running():
            service.restart()
        checkout.finish()
    except (Exception, KeyboardInterrupt) as err:
        raise UpdateError(f"The old version could not be put back: {str(err) or 'it was interrupted'}\n"
                          f"Try again with: natterpad update\nOr by hand: cd {_FOLDER} && "
                          "git reset --keep refs/natterpad/previous && uv sync --locked && ./install.sh && "
                          "natterpad restart") from err


def _forget_compiled() -> None:
    """Python goes by a file's size and second, which two versions of a file can share."""
    for cache in (_FOLDER / "natterpad").rglob("__pycache__"):
        shutil.rmtree(cache, ignore_errors=True)


def _run(*command: str) -> None:
    if subprocess.run(command, cwd=_FOLDER).returncode:
        raise UpdateError(f"{Path(command[0]).name} failed")


def _find_uv() -> str:
    found = shutil.which("uv") or next((str(path) for path in _UV_PLACES if path.is_file()), None)
    if not found:
        raise UpdateError("uv wasn't found. See https://docs.astral.sh/uv/ to install it.")
    return found


def _say(text: str) -> None:
    """The terminal may be gone, which must not stop things being put back."""
    with contextlib.suppress(OSError):
        print(text, flush=True)
