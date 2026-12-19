"""Starts and restarts the Windows app."""
import ctypes
import subprocess
import sys
from pathlib import Path

from .environment import fresh_environment
from .instance import stop_running


def start(*arguments: str) -> None:
    """Start the app from its own folder, whichever folder this process is in."""
    if getattr(sys, "frozen", False):
        app = Path(sys.executable).with_name("Natterpad.exe")
        command, folder = [str(app)], app.parent
    else:
        command, folder = [sys.executable, "-m", "natterpad"], Path(__file__).parents[2]
    subprocess.Popen([*command, *arguments], env=fresh_environment(), cwd=folder)


def restart() -> None:
    if not stop_running():
        raise OSError("Natterpad did not stop. Quit it from its icon near the clock, then start it again.")
    start("--restarted")
    if ctypes.windll.shell32.IsUserAnAdmin():
        print("This terminal runs as administrator, so Natterpad now does too. "
              "To undo that, quit it and start it from the Start menu.")
    print("Natterpad is restarting. Its icon near the clock shows when it is ready.")
