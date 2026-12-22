"""The systemd service, as far as updates and the tray menu need to know about it."""
import os
import subprocess
import time
from pathlib import Path

from ..settings import config_dir
from ..updates.errors import UpdateError
from .quiet import running_version

_UNIT = config_dir().parent / "systemd/user/natterpad.service"
_POLL = 0.5
_SETTLE = 5.0  # it opens the keypad just after it first answers


def is_installed(folder: Path) -> bool:
    """False too if the service starts a copy in another folder."""
    return _UNIT.is_file() and f"ExecStart={folder}/run.sh" in _UNIT.read_text().splitlines()


def is_running() -> bool:
    return _show("ActiveState") in ("active", "activating")


def is_this_process() -> bool:
    """False if this copy was started by hand."""
    try:
        return _show("MainPID") == str(os.getpid())
    except (OSError, UpdateError):
        return False


def stop() -> None:
    """Until the next login, or `natterpad restart`."""
    _systemctl("stop", "natterpad")


def restart() -> None:
    _systemctl("daemon-reload")
    _systemctl("restart", "natterpad")


def starts(version: str, seconds: float) -> bool:
    """Whether the service that was just restarted gets ready as this version, and stays up."""
    crashes = _show("NRestarts")
    deadline = time.monotonic() + seconds
    ready_at = None
    while time.monotonic() < deadline:
        if _show("NRestarts") != crashes or not is_running():
            return False
        if ready_at is None and running_version() == version:
            ready_at = time.monotonic()
        if ready_at is not None and time.monotonic() - ready_at > _SETTLE:
            return True
        time.sleep(_POLL)
    return False


def _show(name: str) -> str:
    value = _systemctl("show", "natterpad", "--value", f"--property={name}").strip()
    if not value:
        raise UpdateError("systemctl --user doesn't say how the natterpad service is")
    return value


def _systemctl(*arguments: str) -> str:
    result = subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True)
    if result.returncode:
        raise UpdateError(f"systemctl --user {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout
