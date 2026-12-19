"""Captures from the AU05 microphone via PipeWire."""
import logging
import re
import signal
import subprocess
import threading
from collections.abc import Callable
from functools import partial

from ..config import SAMPLE_RATE
from ..recording import Recording

log = logging.getLogger(__name__)

# The dongle serial changes between units and firmware flashes. Match this AU05
# analogue input only, so a different microphone is never recorded.
_MIC_NODE_PATTERN = r'node\.name = "(alsa_input\.usb-AU05_AU05_[^"]+\.analog-stereo)"'


def find_mic_node() -> str | None:
    """The AU05 analogue input, whatever serial this dongle currently has."""
    out = subprocess.run(["pw-cli", "ls", "Node"], capture_output=True, text=True, timeout=5).stdout
    match = re.search(_MIC_NODE_PATTERN, out)
    return match.group(1) if match else None


class PipeWireSource:
    def __init__(self, node: str, feed: Callable[[bytes], None]) -> None:
        self._feed = feed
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
        while chunk := stream.read(SAMPLE_RATE * 2 // 10):  # 0.1s of mono s16
            self._feed(chunk)

    def close(self) -> None:
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGINT)
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
        self._reader.join(timeout=1)


def start_recording() -> Recording | None:
    node = find_mic_node()
    if not node:
        log.warning("AU05 microphone not present; not recording")
        return None
    log.info("recording from %s", node)
    return Recording(partial(PipeWireSource, node))
