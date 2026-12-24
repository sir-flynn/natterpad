"""Captures from the AU05 microphone via PipeWire, or from the computer's own if asked to."""
import logging
import re
import signal
import subprocess
import tempfile
import threading
from collections.abc import Callable
from functools import cache, partial

from ..config import SAMPLE_RATE
from ..consent import MissingMicrophone, check, chosen
from ..recording import Recording
from .default_microphone import find_all, find_default

log = logging.getLogger(__name__)

# The dongle serial changes between units and firmware flashes. Match this AU05
# analogue input only, so a different microphone is never recorded by the keypad's key.
_MIC_NODE_PATTERN = r'node\.name = "(alsa_input\.usb-AU05_AU05_[^"]+\.analog-stereo)"'

# Without the last two, WirePlumber moves a recording of the default input along when another input becomes the default,
# or, with only the first, ends it at once. A mixer could also move it to another microphone.
_STAY = "{ node.dont-fallback = true node.dont-reconnect = true node.dont-move = true }"


def find_mic_node() -> str | None:
    """The AU05 analogue input, whatever serial this dongle currently has."""
    out = subprocess.run(["pw-cli", "ls", "Node"], capture_output=True, text=True, timeout=5).stdout
    match = re.search(_MIC_NODE_PATTERN, out)
    return match.group(1) if match else None


@cache
def _raw_option() -> list[str]:
    """Newer versions of pw-record need --raw for plain samples. Older ones send nothing else, and refuse it."""
    usage = subprocess.run(["pw-record", "--help"], capture_output=True, text=True, timeout=5, check=True).stdout
    return ["--raw"] if "--raw" in usage else []


class PipeWireSource:
    def __init__(self, node: str, feed: Callable[[bytes], None]) -> None:
        self._node = node
        self._feed = feed
        self._closing = False
        self._errors = tempfile.TemporaryFile()  # a pipe could fill up and stop the sound
        self._proc = subprocess.Popen(
            ["pw-record", "--target", node, "-P", _STAY,
             "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16",
             "--latency", "40ms", *_raw_option(), "-"],
            stdout=subprocess.PIPE, stderr=self._errors,
        )
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        with self._proc.stdout as sound, self._errors as errors:
            while chunk := sound.read(SAMPLE_RATE * 2 // 10):  # 0.1s of mono s16
                self._feed(chunk)
            if not self._closing:
                errors.seek(0)
                reason = errors.readline().decode(errors="replace").strip().replace(self._node, "the microphone")
                log.warning("pw-record stopped by itself: %s", reason or "it gave no reason")

    def close(self) -> None:
        self._closing = True
        if self._proc.poll() is None:
            self._proc.send_signal(signal.SIGINT)
            try:
                self._proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self._proc.kill()
                self._proc.wait()
        self._reader.join(timeout=1)


def start_other_recording() -> Recording | None:
    """From the one that the user chose, or else the one in the desktop's settings. Its name can hold a person's, so it
    is never logged.

    Raises NotOpened if the chosen one is missing, or the user doesn't know yet that it is this one.
    """
    if (wanted := chosen()) and wanted.id not in (there.id for there in find_all()):
        raise MissingMicrophone(wanted)
    microphone = wanted or find_default()
    if not microphone:
        log.warning("no other microphone present; not recording")
        return None
    check(microphone)
    log.info("recording from another microphone")
    return Recording(partial(PipeWireSource, microphone.id), microphone.name)


def start_recording() -> Recording | None:
    node = find_mic_node()
    if not node:
        log.warning("AU05 microphone not present; not recording")
        return None
    log.info("recording from %s", node)
    return Recording(partial(PipeWireSource, node))
