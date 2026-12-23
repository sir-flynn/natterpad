"""Runs one of our scripts with the system's Python, which has GTK and D-Bus, and sends it what to show."""
import contextlib
import json
import logging
import os
import queue
import select
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

SYSTEM_PYTHON = "/usr/bin/python3"
_START_SECONDS = 5.0
_RETRY_SECONDS = 60.0
_STUCK_SECONDS = 3.0
_PASSED_ON = {"DISPLAY", "XAUTHORITY", "HOME", "LANG", "PATH", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS",
              "XDG_CURRENT_DESKTOP"}


def script(name: str) -> tuple[str, ...]:
    return SYSTEM_PYTHON, "-I", str(Path(__file__).with_name(name))


def _environment() -> dict[str, str]:
    """Only what GTK needs, so that nothing else can change what the helper loads."""
    kept = {name: value for name, value in os.environ.items() if name in _PASSED_ON or name.startswith("LC_")}
    return {**kept, "GDK_BACKEND": "x11", "NO_AT_BRIDGE": "1"}


class Helper:
    """Sends from its own thread, so that a helper in trouble can never hold up dictation."""

    def __init__(self, name: str, command: tuple[str, ...], on_answer: Callable[[str], None] | None = None,
                 on_end: Callable[[], None] = lambda: None) -> None:
        """on_answer is called with each line that the helper prints, on a thread of its own, and on_end after them."""
        self._name = name
        self._command = command
        self._on_answer = on_answer
        self._on_end = on_end
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._failed_at: float | None = None
        self._messages: queue.Queue[dict] = queue.Queue()
        threading.Thread(target=self._send, name=name, daemon=True).start()

    def start(self) -> bool:
        """False if it doesn't work on this desktop."""
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return True
            if self._failed_at is not None and time.monotonic() - self._failed_at < _RETRY_SECONDS:
                return False
            self._clear_up()
            try:
                self._proc = self._launch()
            except OSError as err:
                if self._failed_at is None:  # said once, however often it is tried again
                    log.warning("the %s cannot be used: %s", self._name, err)
                self._proc, self._failed_at = None, time.monotonic()
                return False
            self._failed_at = None
            if self._on_answer:
                threading.Thread(target=self._read, args=(self._proc,), name=f"{self._name} answers",
                                 daemon=True).start()
            return True

    def send(self, message: dict) -> None:
        """An empty message says that there is nothing to show, so no helper is started for it."""
        self._messages.put(message)

    def _clear_up(self) -> None:
        """Let go of a helper that has ended."""
        if self._proc:
            self._proc.wait()
            self._proc.stdout.close()
            with contextlib.suppress(OSError):  # what it never read
                self._proc.stdin.close()

    def _launch(self) -> subprocess.Popen:
        # The accessibility bridge is off so that the pop-up is never mistaken for the window in use.
        # What GTK prints is dropped, because it must not put words in the log.
        proc = subprocess.Popen(self._command, text=True, bufsize=1, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                env=_environment())
        ready, _, _ = select.select([proc.stdout], [], [], _START_SECONDS)
        if not ready or proc.stdout.readline() != "ready\n":
            proc.kill()
            proc.communicate()
            raise OSError("its helper did not start")
        os.set_blocking(proc.stdin.fileno(), False)  # see _write
        return proc

    def _read(self, proc: subprocess.Popen) -> None:
        with contextlib.suppress(ValueError):  # closed, as the helper has ended
            for line in proc.stdout:
                self._on_answer(line)
        self._on_end()

    def _send(self) -> None:
        while True:
            message = self._messages.get()
            if not message and not self._proc:
                continue
            if not self.start() or not (proc := self._proc):  # another thread may just have failed to start it
                continue
            try:
                _write(proc.stdin.fileno(), json.dumps(message).encode() + b"\n")
            except (OSError, ValueError) as err:
                proc.kill()  # what it last showed would stay on the screen
                proc.wait()  # so that the next message starts a fresh one
                log.warning("the %s stopped: %s", self._name, type(err).__name__)


def _write(pipe: int, data: bytes) -> None:
    """A long message may not fit in the pipe at once, and a stuck helper never makes room for the rest."""
    deadline = time.monotonic() + _STUCK_SECONDS
    while data:
        if not select.select([], [pipe], [], max(0, deadline - time.monotonic()))[1]:
            raise TimeoutError
        data = data[os.write(pipe, data):]
