"""Captures from the AU05 microphone with PortAudio."""
import logging
import threading
import time
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

import sounddevice as sd

from ..config import SAMPLE_RATE
from ..recording import Recording
from .devices import MICROPHONE, find_input

log = logging.getLogger(__name__)

_BUFFER_SECONDS = 0.1
_SILENT_SECONDS = 1.0


class AudioSystem(NamedTuple):
    """Which of PortAudio's systems to use, and the extra settings its streams need."""
    name: str
    stream_settings: object = None


class PortAudioSource:
    def __init__(self, device: int, stream_settings: object, feed: Callable[[bytes], None]) -> None:
        self._feed = feed
        self._closed = False
        self._lock = threading.Lock()
        self.last_audio = time.monotonic()
        self._stream = sd.RawInputStream(
            device=device, samplerate=SAMPLE_RATE, channels=1, dtype="int16", latency=_BUFFER_SECONDS,
            extra_settings=stream_settings, callback=self._on_audio,
        )
        try:
            self._stream.start()
            self.last_audio = time.monotonic()
        except sd.PortAudioError:
            self.close()
            raise

    def _on_audio(self, data, _frames, _time, _status) -> None:
        self.last_audio = time.monotonic()
        self._feed(bytes(data))

    def close(self) -> None:
        """Safe to repeat. The stream must not be touched after PortAudio restarts."""
        with self._lock:
            if not self._closed:
                self._closed = True
                self._stream.close()
                del self._feed  # it leads to all that was heard, and Microphone keeps its last source


class Microphone:
    def __init__(self, system: AudioSystem, pattern: str = MICROPHONE) -> None:
        self._system = system
        self._pattern = pattern
        self._source: PortAudioSource | None = None

    def prepare(self) -> None:
        """Call first on the thread that records, because PortAudio sets up Windows audio per thread."""
        self._refresh()

    def start_recording(self) -> Recording | None:
        for attempt in ("known devices", "fresh devices"):
            if attempt == "fresh devices":
                self._refresh()
            device = self._find()
            if device is None:
                continue
            try:
                log.info("recording from %s", sd.query_devices(device)["name"])
                return Recording(partial(self._open, device))
            except sd.PortAudioError as err:
                log.warning("cannot open the microphone (%s): %s", attempt, err)
        log.warning("AU05 microphone not available; not recording")
        return None

    def silent(self) -> bool:
        """True once audio has stopped arriving, as when the dongle is unplugged."""
        return self._source is not None and time.monotonic() - self._source.last_audio > _SILENT_SECONDS

    def _open(self, device: int, feed: Callable[[bytes], None]) -> PortAudioSource:
        self._source = PortAudioSource(device, self._system.stream_settings, feed)
        return self._source

    def _find(self) -> int | None:
        for index, api in enumerate(sd.query_hostapis()):
            if api["name"] == self._system.name:
                return find_input(sd.query_devices(), index, self._pattern)
        return None

    def _refresh(self) -> None:
        """PortAudio lists devices only when it starts, so restart it to see a replugged dongle."""
        if self._source:
            self._source.close()
        sd._terminate()
        sd._initialize()
