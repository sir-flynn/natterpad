"""Push-to-talk audio capture from the AU05 microphone via PipeWire."""
import logging
import os
import re
import signal
import stat
import subprocess
import tempfile
import time
import wave
from pathlib import Path

from .config import MIC_NODE_PATTERN, MIN_RECORDING_SECONDS, RUNTIME_DIR, SAMPLE_RATE, TAIL_SECONDS

log = logging.getLogger(__name__)


def find_mic_node() -> str | None:
    """The AU05 analogue input, whatever serial this dongle currently has."""
    out = subprocess.run(["pw-cli", "ls", "Node"], capture_output=True, text=True, timeout=5).stdout
    match = re.search(MIC_NODE_PATTERN, out)
    return match.group(1) if match else None


def secure_runtime_dir() -> None:
    RUNTIME_DIR.mkdir(mode=0o700, exist_ok=True)
    st = RUNTIME_DIR.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise RuntimeError(f"unsafe runtime dir {RUNTIME_DIR}")


class Recording:
    """One push-to-talk utterance, written to its own private WAV file."""

    def __init__(self, node: str) -> None:
        fd, name = tempfile.mkstemp(dir=RUNTIME_DIR, suffix=".wav")
        os.close(fd)
        self.path = Path(name)
        self.released_at = 0.0
        self.generation = 0
        self._proc = subprocess.Popen(
            ["pw-record", "--target", node, "-P", "{ node.dont-fallback = true }",
             "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16", name],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
        )

    def release(self) -> None:
        self.released_at = time.monotonic()

    def finish(self) -> Path | None:
        """Capture a short tail, stop pw-record; return the WAV if it holds usable speech."""
        time.sleep(max(0.0, self.released_at + TAIL_SECONDS - time.monotonic()))
        self._proc.send_signal(signal.SIGINT)
        try:
            _, err = self._proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
            self._proc.communicate()
            log.warning("pw-record hung; recording dropped")
            return self.discard()
        if self._proc.returncode not in (0, -signal.SIGINT):
            log.warning("pw-record exited %s: %s", self._proc.returncode, err.decode(errors="replace").strip())
        try:
            with wave.open(str(self.path), "rb") as wav:
                seconds = wav.getnframes() / SAMPLE_RATE
        except (wave.Error, EOFError, OSError):
            return self.discard()
        return self.path if seconds >= MIN_RECORDING_SECONDS else self.discard()

    def abort(self) -> None:
        """Stop a recording that should not be transcribed."""
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGINT)
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
        self.path.unlink(missing_ok=True)

    def discard(self) -> None:
        self.path.unlink(missing_ok=True)
        return None


def start_recording() -> Recording | None:
    node = find_mic_node()
    if not node:
        log.warning("AU05 microphone not present; not recording")
        return None
    log.info("recording from %s", node)
    return Recording(node)
