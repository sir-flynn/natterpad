"""Restarts the Linux service."""
import subprocess


def restart() -> None:
    result = subprocess.run(["systemctl", "--user", "restart", "natterpad"], capture_output=True, text=True)
    if result.returncode:
        raise OSError(result.stderr.strip() or "the natterpad service could not be restarted")
    print("Natterpad is restarting. It is ready in a few seconds.")
