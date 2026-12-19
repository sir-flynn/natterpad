"""Restarts the Linux service."""
import subprocess


def restart() -> None:
    result = subprocess.run(["systemctl", "--user", "restart", "vibekey"], capture_output=True, text=True)
    if result.returncode:
        raise OSError(result.stderr.strip() or "the vibekey service could not be restarted")
    print("VibeKey is restarting. It is ready in a few seconds.")
