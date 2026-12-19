"""Starts and restarts the Mac app."""
import subprocess
import sys
from pathlib import Path

from .instance import stop_running
from .paths import app_bundle


def start(*arguments: str) -> None:
    """The app is opened by macOS, because a permission belongs to whichever app started a program."""
    bundle = app_bundle()
    if bundle:
        if subprocess.run(["/usr/bin/open", "-n", str(bundle), "--args", *arguments]).returncode:
            raise OSError(f"macOS could not open {bundle}")
    else:
        subprocess.Popen([sys.executable, "-m", "natterpad", *arguments], cwd=Path(__file__).parents[2],
                         start_new_session=True)


def restart() -> None:
    if not stop_running():
        raise OSError("Natterpad did not stop. Quit it from its menu bar icon, then start it again.")
    start("--restarted")
    print("Natterpad is restarting. Its menu bar icon shows when it is ready.")
