"""Keeps one Natterpad running per login session, and lets the installer stop it."""
import ctypes
import threading
from collections.abc import Callable

from .winapi import ERROR_FILE_NOT_FOUND, EVENT_MODIFY_STATE, INFINITE, WAIT_ABANDONED, WAIT_OBJECT_0, kernel32

_MUTEX = r"Local\NatterpadRunning"
_STOP_EVENT = r"Local\NatterpadStop"
_WAIT_MS = 15_000


class Instance:
    def __init__(self) -> None:
        self._mutex = _check(kernel32.CreateMutexW(None, False, _MUTEX))
        self._stop = _check(kernel32.CreateEventW(None, False, False, _STOP_EVENT))

    def claim(self, wait: bool) -> bool:
        """False if Natterpad is already running. wait allows an old one time to finish."""
        result = kernel32.WaitForSingleObject(self._mutex, _WAIT_MS if wait else 0)
        return result in (WAIT_OBJECT_0, WAIT_ABANDONED)

    def on_stop(self, action: Callable[[], None]) -> None:
        threading.Thread(target=self._wait_for_stop, args=(action,), daemon=True).start()

    def _wait_for_stop(self, action: Callable[[], None]) -> None:
        kernel32.WaitForSingleObject(self._stop, INFINITE)
        action()


def stop_running() -> bool:
    """Ask a running Natterpad to quit and wait for it. True when none is left."""
    event = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, _STOP_EVENT)
    if not event:
        if ctypes.get_last_error() == ERROR_FILE_NOT_FOUND:
            return True
        raise ctypes.WinError(ctypes.get_last_error())  # such as one started as administrator
    kernel32.SetEvent(event)
    return Instance().claim(wait=True)


def _check(handle: int | None) -> int:
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    return handle
