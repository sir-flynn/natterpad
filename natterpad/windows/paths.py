"""Where the installed app keeps its files. The uninstaller deletes DATA_DIR."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ["LOCALAPPDATA"], "Natterpad")
MODELS_DIR = DATA_DIR / "models"
CUDA_DIR = DATA_DIR / "cuda"
REPORT_FILE = DATA_DIR / "stats.txt"  # what the tray menu shows
UPDATES_DIR = DATA_DIR / "updates"
LOG_FILE = DATA_DIR / "logs" / "natterpad.log"
