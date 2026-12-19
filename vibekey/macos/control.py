"""Restarts the Mac app from the command line."""
from .instance import stop_running
from .launch import launch


def restart() -> None:
    if not stop_running():
        raise OSError("VibeKey did not stop. Quit it from its menu bar icon, then start it again.")
    launch("--restarted")
    print("VibeKey is restarting. Its menu bar icon shows when it is ready.")
