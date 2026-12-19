"""Where the Mac app keeps its files, and where the app itself is."""
import sys
from pathlib import Path

from ..settings import config_dir

DATA_DIR = config_dir()
MODELS_DIR = DATA_DIR / "models"
LOCK_FILE = DATA_DIR / "running.lock"
REPORT_FILE = DATA_DIR / "stats.txt"  # what the menu shows
SETTINGS_SCRIPT = DATA_DIR / "settings.command"
LOG_FILE = Path.home() / "Library/Logs/Natterpad/natterpad.log"


def app_bundle() -> Path | None:
    """Natterpad.app, or None when running from source."""
    return Path(sys.executable).parents[2] if getattr(sys, "frozen", False) else None
