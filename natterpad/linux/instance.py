"""Keeps one Natterpad running per user."""
import fcntl
import os
import sys
from pathlib import Path
from typing import TextIO

_RUNNING = "Natterpad is already running. Stop it first with: systemctl --user stop natterpad"


def claim_instance(name: str = "natterpad", running: str = _RUNNING) -> TextIO:
    """Exit if a copy with this name is running. The lock lasts as long as the returned file is open."""
    folder = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    lock = Path(folder, f"{name}.lock").open("w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        sys.exit(running)
    return lock
