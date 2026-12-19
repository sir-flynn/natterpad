"""Static configuration for the Ulanzi AU05 VibeKey daemon."""
import os
from pathlib import Path

VENDOR_ID = 0xFFF1
PRODUCT_ID = 0x00DD
KEYBOARD_NAME = "AU05 AU05 Keyboard"

# The dongle serial changes between units and firmware flashes. Match this AU05
# analogue input only, so a different microphone is never recorded.
MIC_NODE_PATTERN = r'node\.name = "(alsa_input\.usb-AU05_AU05_[^"]+\.analog-stereo)"'
SAMPLE_RATE = 16000
MIN_RECORDING_SECONDS = 0.35
MAX_RECORDING_SECONDS = 600.0  # a stuck key must not record for ever

# The default model is pinned to one commit, so an upstream change is never picked up unseen.
_PINNED_MODEL = "dropbox-dash/faster-whisper-large-v3-turbo"
_PINNED_REVISION = "0a363e9161cbc7ed1431c9597a8ceaf0c4f78fcf"
WHISPER_MODEL = os.environ.get("VIBEKEY_MODEL", _PINNED_MODEL)
WHISPER_REVISION = _PINNED_REVISION if WHISPER_MODEL == _PINNED_MODEL else None
WHISPER_DEVICE = os.environ.get("VIBEKEY_DEVICE", "cuda")
WHISPER_COMPUTE = os.environ.get("VIBEKEY_COMPUTE", "int8_float16")
WHISPER_LANGUAGE = "en"

RESCAN_SECONDS = 2.0
TAIL_SECONDS = 0.25
STALE_SECONDS = 10.0 if WHISPER_DEVICE == "cuda" else 60.0  # later than this, text is not typed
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

# Names written exactly like this, however Whisper spells or splits them.
SPELLINGS = ("scOS", "WhatsApp", "VibeKey", "GitHub", "YouTube")

# Lifetime counts for `vibekey stats`. Numbers only.
STATS_ENABLED = os.environ.get("VIBEKEY_STATS", "1") != "0"
STATS_FILE = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "vibekey/stats.json"
