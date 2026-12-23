"""Settings shared by every platform."""
import os
import sys
from pathlib import Path

SAMPLE_RATE = 16000
MIN_RECORDING_SECONDS = 0.35
MAX_RECORDING_SECONDS = 600.0  # a stuck key must not record for ever
OTHER_MAX_RECORDING_SECONDS = 180.0  # the same for the computer's own microphone, which may hear a whole room

# The default model is pinned to one commit, so an upstream change is never picked up unseen.
PINNED_MODEL = "dropbox-dash/faster-whisper-large-v3-turbo"
PINNED_REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
# Without an NVIDIA GPU, that one is too slow on most processors for words to appear while you talk.
CPU_MODEL = "Systran/faster-whisper-small.en"
CPU_REVISION = "d1d751a5f8271d482d14ca55d9e2deeebbae577f"
CPU_THREADS = min(8, max(4, (os.cpu_count() or 4) // 2))  # more than CTranslate2 uses by default
WHISPER_LANGUAGE = "en"

RESCAN_SECONDS = 2.0
TAIL_SECONDS = 0.25
STALE_SECONDS = {"cuda": 10.0, "cpu": 60.0}  # later than this, text is not typed
MAX_FAILURES = 3

# A phrase waits this long for its window to be focused again. The short delay
# after that lets the keys used to switch windows be let go.
RESUME_SECONDS = 60.0
RESUME_DELAY = 0.5
RESUME_POLL = 0.1

# While the mic key is held, transcribe often and type words whose end is this
# far behind the latest audio. The tail is typed on release.
PARTIAL_INTERVAL = 0.3
COMMIT_LAG = 0.5
PARTIAL_CONTEXT = 1.0

# Lifetime counts for `natterpad stats`. Numbers only.
if sys.platform == "win32":
    STATS_FILE = Path(os.environ["APPDATA"], "Natterpad", "stats.json")
elif sys.platform == "darwin":
    STATS_FILE = Path.home() / "Library/Application Support/Natterpad/stats.json"
else:
    STATS_FILE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "natterpad/stats.json"
LIVE_FILE = STATS_FILE.with_name("talking.json")  # the same for phrases that are still being said
