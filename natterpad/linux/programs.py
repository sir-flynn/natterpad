"""Opens files and terminals for the tray menu."""
import os
import shutil
import subprocess
from pathlib import Path

from ..settings import SETTINGS, Setting
from .helper import SYSTEM_PYTHON, script

ROOT = Path(__file__).resolve().parents[2]
APP_ID = "io.github.sir_flynn.natterpad"  # how the desktop knows the window and the talk key
_WINDOW = script("stats_window.py")
_DRAW = (str(ROOT / ".venv/bin/python"), "-m", "natterpad.linux.stats_picture")  # run in ROOT
STATS_WINDOW = (*_WINDOW, APP_ID, "stats", *_DRAW)
_HAS_GTK = "import gi; gi.require_version('Gtk', '4.0')"
# How each terminal takes a command. The first two are whichever one the user prefers.
_TERMINALS = (("xdg-terminal-exec",), ("x-terminal-emulator", "-e"), ("gnome-terminal", "--"), ("ptyxis", "--"),
              ("konsole", "-e"), ("xfce4-terminal", "-x"), ("foot",), ("kitty",), ("alacritty", "-e"), ("xterm", "-e"))
_THEN_WAIT = '"$@"; printf "\\nPress Enter to close this window."; read -r _'
_THEN_STAY = '"$@"; exec "${SHELL:-sh}"'


def open_file(target: str, token: str) -> None:
    """A file or a web page, in whichever program the user has chosen for it."""
    _launch(token, "xdg-open", target)


def open_command(name: str, token: str, stay: bool = False) -> None:
    """Runs `natterpad NAME` in a terminal, which then waits for Enter, or for more commands."""
    _open_terminal(token, "sh", "-c", _THEN_STAY if stay else _THEN_WAIT, "sh", str(ROOT / "run.sh"), name)


def has_window() -> bool:
    return not subprocess.run([SYSTEM_PYTHON, "-Ic", _HAS_GTK], stderr=subprocess.DEVNULL).returncode


def open_window(page: str, token: str) -> None:
    """The stats or the settings. In a terminal where GTK is missing."""
    if not has_window():
        open_command(page, token, stay=page == "settings")
        return
    _launch(token, *_WINDOW, APP_ID, page, *_DRAW, folder=ROOT)


def open_log(token: str) -> None:
    _open_terminal(token, "journalctl", "--user", "--unit=natterpad", "--pager-end")


def _open_terminal(token: str, *command: str) -> None:
    terminal = next((terminal for terminal in _TERMINALS if shutil.which(terminal[0])), None)
    if not terminal:
        raise OSError("no terminal app was found")
    _launch(token, *terminal, *command)


def _launch(token: str, *command: str, folder: Path = Path.home()) -> None:
    """As a unit of its own. Inside our service, it would end when that restarts, and could not use sudo.

    KillMode=process leaves a browser or editor open when the program that started it has ended.
    systemd would replace variables such as ${HOME} itself, unless each $ is doubled.
    """
    result = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", "--property=KillMode=process",
                             f"--working-directory={folder}",
                             *([f"--setenv=XDG_ACTIVATION_TOKEN={token}"] if token else []), *_overrides(), "--",
                             *(part.replace("$", "$$") for part in command)],
                            capture_output=True, text=True)
    if result.returncode:
        raise OSError(f"{command[0]} could not be opened: {result.stderr.strip()}")


def _overrides() -> list[str]:
    """Settings from the environment of our service, which a unit of its own would not know about."""
    variables = map(Setting.variable, SETTINGS)
    return [f"--setenv={variable}={os.environ[variable]}" for variable in variables if variable in os.environ]
