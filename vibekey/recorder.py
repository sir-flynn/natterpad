"""Push-to-talk audio capture from the AU05 microphone via PipeWire."""
import os
import signal
import stat
import subprocess
import time
from pathlib import Path

from .config import MIC_NODE, MIN_RECORDING_SECONDS, RUNTIME_DIR, SAMPLE_RATE


class Recorder:
    def __init__(self) -> None:
        RUNTIME_DIR.mkdir(mode=0o700, exist_ok=True)
        st = RUNTIME_DIR.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
            raise RuntimeError(f"unsafe runtime dir {RUNTIME_DIR}")
        self._proc: subprocess.Popen | None = None
        self._path = RUNTIME_DIR / "utterance.wav"
        self._started = 0.0

    @property
    def active(self) -> bool:
        return self._proc is not None

    def start(self) -> None:
        if self._proc:
            return
        self._path.unlink(missing_ok=True)
        self._started = time.monotonic()
        self._proc = subprocess.Popen(
            ["pw-record", "--target", MIC_NODE, "--rate", str(SAMPLE_RATE),
             "--channels", "1", "--format", "s16", str(self._path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )

    def stop(self) -> Path | None:
        """Stop recording; return the WAV path, or None if too short to be speech."""
        if not self._proc:
            return None
        proc, self._proc = self._proc, None
        proc.send_signal(signal.SIGINT)
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        if time.monotonic() - self._started < MIN_RECORDING_SECONDS or not self._path.exists():
            self.discard()
            return None
        return self._path

    def discard(self) -> None:
        self._path.unlink(missing_ok=True)
