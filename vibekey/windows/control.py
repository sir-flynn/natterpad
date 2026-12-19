"""Restarts the Windows app from the command line."""
import subprocess
import sys
from pathlib import Path

from .environment import fresh_environment
from .instance import stop_running


def restart() -> None:
    if not stop_running():
        raise OSError("VibeKey did not stop. Quit it from its icon near the clock, then start it again.")
    if getattr(sys, "frozen", False):
        command = [str(Path(sys.executable).with_name("VibeKey.exe"))]
    else:
        command = [sys.executable, "-m", "vibekey"]
    subprocess.Popen(command, env=fresh_environment(), cwd=Path.home())
    print("VibeKey is restarting. Its icon near the clock shows when it is ready.")
