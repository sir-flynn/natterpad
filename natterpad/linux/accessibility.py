"""Whether apps tell which text box is in use. That is a switch of the desktop, which Natterpad never changes itself."""
import subprocess

TURN_ON = "gsettings set org.gnome.desktop.interface toolkit-accessibility true"
_ASK = ("busctl", "--user", "--auto-start=no", "--timeout=2", "get-property",
        "org.a11y.Bus", "/org/a11y/bus", "org.a11y.Status", "IsEnabled")


def switched_off() -> bool:
    """False too if the desktop doesn't say."""
    try:
        return subprocess.run(_ASK, capture_output=True, text=True, timeout=5).stdout.strip() == "b false"
    except (OSError, subprocess.SubprocessError):
        return False
