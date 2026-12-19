"""Starts VibeKey as its own app."""
import subprocess
import sys

from .paths import app_bundle


def launch(*arguments: str) -> None:
    """The app is opened by macOS, because a permission belongs to whichever app started a program."""
    bundle = app_bundle()
    if bundle:
        command = ["/usr/bin/open", "-n", str(bundle), "--args", *arguments]
    else:
        command = [sys.executable, "-m", "vibekey", *arguments]
    subprocess.Popen(command, start_new_session=True)
