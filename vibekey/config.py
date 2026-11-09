"""Static configuration for the Ulanzi AU05 VibeKey daemon."""
import os
from pathlib import Path

VENDOR_ID = 0xFFF1
PRODUCT_ID = 0x00DD
KEYBOARD_NAME = "AU05 AU05 Keyboard"

MIC_NODE = "alsa_input.usb-AU05_AU05_202606031150-00.analog-stereo"
SAMPLE_RATE = 16000
MIN_RECORDING_SECONDS = 0.35

WHISPER_MODEL = os.environ.get("VIBEKEY_MODEL", "large-v3-turbo")
WHISPER_DEVICE = os.environ.get("VIBEKEY_DEVICE", "cuda")
WHISPER_COMPUTE = os.environ.get("VIBEKEY_COMPUTE", "int8_float16")
WHISPER_LANGUAGE = "en"

RUNTIME_DIR = Path(os.environ["XDG_RUNTIME_DIR"]) / "vibekey"  # per-user tmpfs; no /tmp fallback
RESCAN_SECONDS = 2.0
TAIL_SECONDS = 0.25
STALE_SECONDS = 10.0
MAX_FAILURES = 3
