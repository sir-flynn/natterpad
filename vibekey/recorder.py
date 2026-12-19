"""Push-to-talk audio capture from the AU05 microphone via PipeWire."""
import logging
import os
import re
import signal
import stat
import subprocess
import threading
import time

import numpy as np

from .config import MIC_NODE_PATTERN, RUNTIME_DIR, SAMPLE_RATE
from .cuts import Cut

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
    """One push-to-talk utterance. Raw PCM is readable while the key is still held."""

    def __init__(self, node: str) -> None:
        self.released_at = 0.0
        self.generation = 0
        self.screen = ""
        self.cuts: list[Cut] = []
        self._aborted = False
        self._stopped = False
        self._released = threading.Event()
        self._buf = bytearray()
        self._buf_lock = threading.Lock()
        self._stop_lock = threading.Lock()
        self._proc = subprocess.Popen(
            ["pw-record", "--target", node, "-P", "{ node.dont-fallback = true }",
             "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16",
             "--latency", "40ms", "--raw", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        stream = self._proc.stdout
        if stream is None:
            return
        while True:
            chunk = stream.read(SAMPLE_RATE * 2 // 10)  # 0.1s of mono s16
            if not chunk:
                break
            with self._buf_lock:
                self._buf.extend(chunk)

    @property
    def aborted(self) -> bool:
        return self._aborted

    @property
    def released(self) -> bool:
        return self._released.is_set()

    def samples(self) -> np.ndarray:
        with self._buf_lock:
            data = bytes(self._buf)
        if len(data) % 2:
            data = data[:-1]
        if not data:
            return np.zeros(0, dtype=np.float32)
        return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0

    def wait(self, timeout: float) -> None:
        self._released.wait(timeout)

    def release(self) -> None:
        self.released_at = time.monotonic()
        self._released.set()

    def stop(self) -> None:
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True
            if self._proc.poll() is None:
                self._proc.send_signal(signal.SIGINT)
                try:
                    self._proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                    self._proc.wait()
            self._reader.join(timeout=1)

    def abort(self) -> None:
        """Stop a recording that should not be transcribed."""
        self._aborted = True
        self.release()
        self.stop()


def start_recording() -> Recording | None:
    node = find_mic_node()
    if not node:
        log.warning("AU05 microphone not present; not recording")
        return None
    log.info("recording from %s", node)
    return Recording(node)
