"""The focused window, and which delete-word chord it understands.

Terminals (VTE) turn Alt+Backspace into the readline/TUI kill-word sequence.
GTK, Chromium, and Electron turn Ctrl+Backspace into delete-previous-word.
A burst of plain Backspaces is not used: the focused app drops some of them,
so one press removes an arbitrary number of characters.
"""
import logging
import select
import subprocess
import threading
from pathlib import Path

log = logging.getLogger(__name__)

_SYSTEM_PYTHON = "/usr/bin/python3"
_LOOKUP = Path(__file__).with_name("active_window.py")
_LOOKUP_SECONDS = 1.0

# AT-SPI application names that translate Ctrl+Backspace into a single
# backspace, and Alt+Backspace into delete-word.
_TERMINALS = {
    "ptyxis",
    "org.gnome.ptyxis",
    "gnome-terminal",
    "gnome-terminal-server",
    "kgx",
    "org.gnome.console",
    "tilix",
    "terminator",
    "blackbox",
    "xfce4-terminal",
    "mate-terminal",
    "xterm",
}


def modifier_for_app(name: str | None) -> str:
    """'alt' in a terminal, 'ctrl' in a graphical app, 'alt' when focus is unknown.

    Ptyxis does not report focus while toolkit accessibility is off, and that
    is the usual dictation target, so an unknown window gets the terminal chord.
    """
    if name is None or name.casefold() in _TERMINALS:
        return "alt"
    return "ctrl"


def focused_app_name() -> str | None:
    """Application name of the window AT-SPI marks active, or None."""
    return _helper.ask()[0] or None


def focused_window() -> str | None:
    """An identity for that window which stays the same when its title changes.

    Empty when no window reports focus, and None when the lookup failed.
    """
    return _helper.ask()[1]


class _Helper:
    """Keeps the lookup process running, because starting it takes most of the time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None

    def ask(self) -> tuple[str | None, str | None]:
        with self._lock:
            try:
                return self._exchange()
            except (OSError, ValueError) as err:
                log.warning("focused window lookup failed: %s", err)
                self._stop()
                return None, None

    def _exchange(self) -> tuple[str, str]:
        if self._proc is None:
            self._proc = subprocess.Popen(
                [_SYSTEM_PYTHON, "-I", str(_LOOKUP)], text=True, bufsize=1,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        self._proc.stdin.write("\n")
        ready, _, _ = select.select([self._proc.stdout], [], [], _LOOKUP_SECONDS)
        if not ready:
            raise TimeoutError("no answer")
        name, identity = self._proc.stdout.readline().rstrip("\n").split("\t")
        return name, identity

    def _stop(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


_helper = _Helper()
