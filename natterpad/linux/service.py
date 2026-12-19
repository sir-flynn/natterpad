"""The systemd service, as far as an update needs to know about it."""
import subprocess
import time
from pathlib import Path

from ..settings import config_dir
from .quiet import running_version

_UNIT = config_dir().parent / "systemd/user/natterpad.service"
_POLL = 0.5
_SETTLE = 5.0  # it opens the keypad just after it first answers
_LONGEST_START = 1800.0  # a release may need a new speech model, which is a large download


def is_installed(folder: Path) -> bool:
    """False too if the service starts a copy in another folder."""
    return _UNIT.is_file() and f"ExecStart={folder}/run.sh" in _UNIT.read_text().splitlines()


def is_running() -> bool:
    return _show("ActiveState") in ("active", "activating")


def restart() -> None:
    _systemctl("daemon-reload")
    result = _systemctl("restart", "natterpad")
    if result.returncode:
        raise OSError(result.stderr.strip() or "the natterpad service could not be restarted")


def starts(version: str) -> bool:
    """Whether the service that was just restarted gets ready as this version, and stays up."""
    crashes = _show("NRestarts")
    deadline = time.monotonic() + _LONGEST_START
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
    return _systemctl("show", "natterpad", "--value", f"--property={name}").stdout.strip()


def _systemctl(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["systemctl", "--user", *arguments], capture_output=True, text=True)
