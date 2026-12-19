"""The focused window, and which delete-word chord it understands.

Terminals (VTE) turn Alt+Backspace into the readline/TUI kill-word sequence.
GTK, Chromium, and Electron turn Ctrl+Backspace into delete-previous-word.
A burst of plain Backspaces is not used: the focused app drops some of them,
so one press removes an arbitrary number of characters.
"""
import logging
import subprocess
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
    return _lookup()[0]


def focused_window() -> str | None:
    """An identity for that window which stays the same when its title changes, or None."""
    return _lookup()[1]


def _lookup() -> tuple[str | None, str | None]:
    try:
        result = subprocess.run([_SYSTEM_PYTHON, "-I", str(_LOOKUP)], capture_output=True, text=True,
                                timeout=_LOOKUP_SECONDS, check=True)
    except (OSError, subprocess.SubprocessError) as err:
        log.warning("focused window lookup failed: %s", err)
        return None, None
    name, _, identity = result.stdout.partition("\n")
    return name.strip() or None, identity.strip() or None
