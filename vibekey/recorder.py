"""Push-to-talk audio capture from the AU05 microphone via PipeWire."""
import logging
import re
import signal
import subprocess
import threading
import time
from collections.abc import Callable

import numpy as np

from .config import MAX_RECORDING_SECONDS, MIC_NODE_PATTERN, SAMPLE_RATE, TAIL_SECONDS
from .cuts import Cut

log = logging.getLogger(__name__)


def find_mic_node() -> str | None:
    """The AU05 analogue input, whatever serial this dongle currently has."""
    out = subprocess.run(["pw-cli", "ls", "Node"], capture_output=True, text=True, timeout=5).stdout
    match = re.search(MIC_NODE_PATTERN, out)
    return match.group(1) if match else None


class Recording:
    """One push-to-talk utterance. Raw PCM is readable while the key is still held."""

    def __init__(self, node: str) -> None:
        self.released_at = 0.0
        self.text = ""  # what the phrase should show
        self.fallback = ""  # the same without corrections, for when deleting is unsafe
        self.screen = ""  # what has been typed of it
        self.typed_at = 0.0
        self.retyped = 0  # characters deleted by corrections
        self.cuts: list[Cut] = []
        self.window: str | None = None  # focused when the key was pressed
        self.away_at = 0.0  # last time another window was focused
        self.disturbed = False  # another key may have moved the cursor or sent the text
        self._aborted = False
        self._stopped = False
        self._released = threading.Event()
        self._buf = bytearray()
        self._buf_lock = threading.Lock()
        self._stop_lock = threading.Lock()
        self._release_lock = threading.Lock()
        self._proc = subprocess.Popen(
            ["pw-record", "--target", node, "-P", "{ node.dont-fallback = true }",
             "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16",
             "--latency", "40ms", "--raw", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()
        self._limit = self._after(MAX_RECORDING_SECONDS, self.release)

    @staticmethod
    def _after(seconds: float, action: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(seconds, action)
        timer.daemon = True
        timer.start()
        return timer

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
        """End the utterance. The microphone closes after the tail, however busy the worker is."""
        with self._release_lock:
            if self.released:
                return
            self.released_at = time.monotonic()
            self._released.set()
        self._limit.cancel()
        self._after(TAIL_SECONDS, self.stop)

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
