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

from ..email_place import is_email
from .text_box import TextBox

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


def _start_lookup() -> subprocess.Popen:
    return subprocess.Popen([_SYSTEM_PYTHON, "-I", str(_LOOKUP)], text=True, bufsize=1,
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)


class _Helper:
    """Keeps the lookup process running, because starting it takes most of the time.

    An answer is the app's name, the window's identity, and when a key or the mouse was last used. None is unknown.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._answer: tuple[str | None, str | None, float | None] | None = None
        self._answered_at = 0.0
        self._can_tell = True  # which window is focused

    def ask(self) -> tuple[str | None, str | None, float | None]:
        asked_at = time.monotonic()
        with self._lock:
            if self._answer and 0 <= asked_at - self._answered_at < _SAME_MOMENT:  # not from before the question
                return self._answer
            try:
                self._answer = self._exchange()
                self._answered_at = time.monotonic()
                return self._answer
            except (OSError, ValueError) as err:
                self._give_up(err)
                return None, None, None

    def place(self) -> tuple[str, str]:
        """The app's name and the window's title, which is not kept."""
        with self._lock:
            try:
                name, _, _, title = self._request("title")
            except (OSError, ValueError) as err:
                self._give_up(err)
                return "", ""
        return name or "", title

    def _give_up(self, err: Exception) -> None:
        log.warning("focused window lookup failed: %s", type(err).__name__)  # its text could hold the title
        self._stop()
        self._answer = None

    def _exchange(self) -> tuple[str | None, str | None, float | None]:
        name, identity, idle, _ = self._request("")
        if (can_tell := identity is not None) != self._can_tell:
            self._can_tell = can_tell
            log.warning("the desktop answers again when asked about its windows" if can_tell else
                        "the desktop can't tell which window is focused, as its accessibility service is missing. "
                        "Logging out and in may help")
        return name, identity, None if idle is None else time.monotonic() - idle

    def _request(self, line: str) -> list:
        if self._proc is None:
            self._proc = _start_lookup()
        self._proc.stdin.write(f"{line}\n")
        ready, _, _ = select.select([self._proc.stdout], [], [], _LOOKUP_SECONDS)
        if not ready:
            raise TimeoutError("no answer")
        return json.loads(self._proc.stdout.readline())

    def _stop(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


_helper = _Helper()
_text_box = TextBox(_start_lookup)  # a process of its own, so that a slow page never holds up the questions above


class DesktopFocus:
    """What the desktop reports about the focused window and the user."""

    def app_name(self) -> str | None:
        return _helper.ask()[0] or None

    def window(self) -> str | None:
        """An identity which stays the same when the window's title changes."""
        return _helper.ask()[1]

    def in_email(self) -> bool:
        app, title = self.place()
        return bool(app) and is_email(app, title)

    def place(self) -> tuple[str, str]:
        return _helper.place()

    def text_box(self) -> str:
        return _text_box.name()

    def last_activity(self) -> float | None:
        """When any key or mouse was last used. Only GNOME reports this."""
        return _helper.ask()[2]

    def clicks_move_cursor(self) -> bool:
        """False in a terminal, where clicking to return leaves the cursor where it was."""
        name = self.app_name()
        return name is None or name.casefold() not in _TERMINALS
