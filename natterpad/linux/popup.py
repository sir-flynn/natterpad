"""Keeps the pop-up's window running in a helper process, and sends it what to show."""
import contextlib
import json
import logging
import os
import queue
import select
import subprocess
import threading
import time
from pathlib import Path

from ..battery import Battery
from ..popup import View

log = logging.getLogger(__name__)

_SYSTEM_PYTHON = "/usr/bin/python3"
_WINDOW = Path(__file__).with_name("popup_window.py")
_START_SECONDS = 5.0
_RETRY_SECONDS = 60.0
_STUCK_SECONDS = 3.0
_PASSED_ON = {"DISPLAY", "XAUTHORITY", "HOME", "LANG", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
              "XDG_CURRENT_DESKTOP"}


def _environment() -> dict[str, str]:
    """Only what GTK needs, so that nothing else can change what the helper loads."""
    kept = {name: value for name, value in os.environ.items() if name in _PASSED_ON or name.startswith("LC_")}
    return {**kept, "GDK_BACKEND": "x11", "NO_AT_BRIDGE": "1"}


class HelperPopup:
    """Sends from its own thread, so that a helper in trouble can never hold up dictation."""

    def __init__(self, command: tuple[str, ...] = (_SYSTEM_PYTHON, "-I", str(_WINDOW))) -> None:
        self.battery: Battery | None = None
        self._command = command
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._failed_at: float | None = None
        self._level = 0
        self._messages: queue.Queue[dict] = queue.Queue()
        threading.Thread(target=self._send, name="popup", daemon=True).start()

    def start(self) -> bool:
        """False if this desktop can't show the window."""
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return True
            if self._failed_at is not None and time.monotonic() - self._failed_at < _RETRY_SECONDS:
                return False
            self._clear_up()
            try:
                self._proc = self._launch()
                self._failed_at = None
                return True
            except OSError as err:
                log.warning("the pop-up cannot be shown: %s", err)
                self._proc, self._failed_at = None, time.monotonic()
                return False

    def show(self, view: View) -> None:
        self._messages.put({"cards": view.cards, "listening": view.listening, "seconds": view.seconds,
                            "hop": view.hop,
                            "battery": self.battery})

    def hide(self) -> None:
        self._messages.put({})

    def hear(self, level: int) -> None:
        if level != self._level:
            self._level = level
            self._messages.put({"level": level})

    def _clear_up(self) -> None:
        """Let go of a helper that has ended."""
        if self._proc:
            self._proc.wait()
            self._proc.stdout.close()
            with contextlib.suppress(OSError):  # what it never read
                self._proc.stdin.close()

    def _launch(self) -> subprocess.Popen:
        # The accessibility bridge is off so that this window is never mistaken for the one in use.
        # What GTK prints is dropped, because it must not put words in the log.
        proc = subprocess.Popen(self._command, text=True, bufsize=1, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env=_environment())
        ready, _, _ = select.select([proc.stdout], [], [], _START_SECONDS)
        if not ready or proc.stdout.readline() != "ready\n":
            proc.kill()
            proc.communicate()
            raise OSError("its window did not start")
        return proc

    def _send(self) -> None:
        while True:
            message = self._messages.get()
            if not message and not self._proc:
                continue
            if not self.start():
                continue
            try:
                if not select.select([], [self._proc.stdin], [], _STUCK_SECONDS)[1]:
                    self._proc.kill()  # its last words would stay on the screen
                    raise TimeoutError
                self._proc.stdin.write(json.dumps(message) + "\n")
            except (OSError, ValueError) as err:
                log.warning("the pop-up stopped: %s", type(err).__name__)
