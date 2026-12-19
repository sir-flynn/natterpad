"""Keeps one Natterpad running per user, and lets the command line stop it."""
import fcntl
import os
import signal
import time

from .paths import LOCK_FILE

_WAIT_SECONDS = 15
_POLL_SECONDS = 0.1


class Instance:
    """Holds a lock on a file with our process number in it. macOS lets go of it when we end."""

    def __init__(self) -> None:
        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        self._file = os.open(LOCK_FILE, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)

    def claim(self, wait: bool) -> bool:
        """False if Natterpad is already running. wait allows an old one time to finish."""
        if not self._lock(_WAIT_SECONDS if wait else 0):
            return False
        os.ftruncate(self._file, 0)
        os.pwrite(self._file, str(os.getpid()).encode(), 0)
        return True

    def stop_other(self) -> bool:
        """Ask a running Natterpad to quit and wait for it. True when none is left."""
        if self._lock(0):
            return True
        time.sleep(_POLL_SECONDS)  # one that has just started may not have replaced the old number yet
        owner = os.pread(self._file, 20, 0)
        if not owner.isdigit():
            return self._lock(_WAIT_SECONDS)  # it has only just started
        os.kill(int(owner), signal.SIGTERM)
        return self._lock(_WAIT_SECONDS)

    def close(self) -> None:
        os.close(self._file)

    def _lock(self, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while True:
            try:
                fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    return False
                time.sleep(_POLL_SECONDS)


def stop_running() -> bool:
    instance = Instance()
    try:
        return instance.stop_other()
    finally:
        instance.close()
