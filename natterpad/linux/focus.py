"""The focused window, and which delete-word chord it understands.

Terminals (VTE) turn Alt+Backspace into the readline/TUI kill-word sequence.
GTK, Chromium, and Electron turn Ctrl+Backspace into delete-previous-word.
A burst of plain Backspaces is not used: the focused app drops some of them,
so one press removes an arbitrary number of characters.
"""
import json
import logging
import select
import subprocess
import threading
import time
from pathlib import Path
from typing import NamedTuple

from ..email_place import is_email

log = logging.getLogger(__name__)

_SYSTEM_PYTHON = "/usr/bin/python3"
_LOOKUP = Path(__file__).with_name("active_window.py")
_LOOKUP_SECONDS = 1.0
_SAME_MOMENT = 0.01  # questions asked together share one lookup, as each word needs more than one answer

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
    "konsole",
    "org.kde.konsole",
    "kitty",
    "alacritty",
    "ghostty",
    "com.mitchellh.ghostty",
    "wezterm",
    "foot",
}


def modifier_for_app(name: str | None) -> str:
    """'alt' in a terminal, 'ctrl' in a graphical app, 'alt' when focus is unknown.

    Ptyxis does not report focus while toolkit accessibility is off, and that
    is the usual dictation target, so an unknown window gets the terminal chord.
    """
    if name is None or name.casefold() in _TERMINALS:
        return "alt"
    return "ctrl"


class _Answer(NamedTuple):
    app: str | None = None
    window: str | None = None
    activity: float | None = None  # when a key or the mouse was last used
    email: bool = False


class _Helper:
    """Keeps the lookup process running, because starting it takes most of the time."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._answer: _Answer | None = None
        self._answered_at = 0.0

    def ask(self) -> _Answer:
        asked_at = time.monotonic()
        with self._lock:
            if self._answer and 0 <= asked_at - self._answered_at < _SAME_MOMENT:  # not from before the question
                return self._answer
            try:
                self._answer = self._exchange()
                self._answered_at = time.monotonic()
                return self._answer
            except (OSError, ValueError) as err:
                log.warning("focused window lookup failed: %s", err)
                self._stop()
                self._answer = None
                return _Answer()

    def _exchange(self) -> _Answer:
        if self._proc is None:
            self._proc = subprocess.Popen(
                [_SYSTEM_PYTHON, "-I", str(_LOOKUP)], text=True, bufsize=1,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            )
        self._proc.stdin.write("\n")
        ready, _, _ = select.select([self._proc.stdout], [], [], _LOOKUP_SECONDS)
        if not ready:
            raise TimeoutError("no answer")
        name, identity, title, idle = json.loads(self._proc.stdout.readline())
        return _Answer(name, identity, None if idle is None else time.monotonic() - idle, is_email(name, title))

    def _stop(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


_helper = _Helper()


class DesktopFocus:
    """What the desktop reports about the focused window and the user."""

    def app_name(self) -> str | None:
        return _helper.ask().app or None

    def window(self) -> str | None:
        """An identity which stays the same when the window's title changes."""
        return _helper.ask().window

    def in_email(self) -> bool:
        return _helper.ask().email

    def last_activity(self) -> float | None:
        """When any key or mouse was last used. Only GNOME reports this."""
        return _helper.ask().activity

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        name = self.app_name()
        return name is None or name.casefold() not in _TERMINALS
