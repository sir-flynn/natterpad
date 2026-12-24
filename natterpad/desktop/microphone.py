"""Captures from the AU05 microphone with PortAudio, or from the computer's own if asked to."""
import logging
import threading
import time
from collections.abc import Callable
from functools import partial
from typing import NamedTuple

import sounddevice as sd

from .. import consent
from ..config import SAMPLE_RATE, TAIL_SECONDS
from ..recording import Recording
from .devices import MICROPHONE, find_all, find_default, find_input

log = logging.getLogger(__name__)

_BUFFER_SECONDS = 0.1
_SILENT_SECONDS = 1.0
_CLOSING_SECONDS = 2 * TAIL_SECONDS  # for the end of the last phrase to be heard


class AudioSystem(NamedTuple):
    """Which of PortAudio's systems to use, and the extra settings its streams need."""
    name: str
    stream_settings: object = None


class PortAudioSource:
    def __init__(self, device: int, stream_settings: object, feed: Callable[[bytes], None]) -> None:
        self._feed = feed
        self.closed = threading.Event()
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
            if not self.closed.is_set():
                self._stream.close()
                self.closed.set()
                del self._feed  # it leads to all that was heard, and Microphone keeps its last source


class Microphone:
    def __init__(self, system: AudioSystem, pattern: str = MICROPHONE) -> None:
        self._system = system
        self._pattern = pattern
        self._source: PortAudioSource | None = None
        self.listed: list[consent.Microphone] = []  # when they were last looked for. Replaced, never changed.
        self.other_name = ""  # of the last one used, if it wasn't the AU05. Only to show: it can hold a person's name.

    def prepare(self) -> None:
        """Call first on the thread that records, because PortAudio sets up Windows audio per thread."""
        self._refresh()

    def start_other_recording(self) -> Recording | None:
        """From the one that the user chose, or else the one in the system's settings, so their list must be fresh.

        Raises NotOpened if the chosen one is missing, or the user doesn't know yet that it is this one.
        """
        began = time.monotonic()
        if self._source and not self._source.closed.wait(0 if self.other_name else _CLOSING_SECONDS):
            log.info("the last phrase is still ending, so the microphones are not listed again")
        else:
            self._refresh()
        if wanted := consent.chosen():
            device = self._find_all().get(wanted.id)
            if device is None:
                raise consent.MissingMicrophone(wanted)
        else:
            device = self._find_default()
        if device is None:
            log.warning("no other microphone available; not recording")
            return None
        name = sd.query_devices(device)["name"]
        consent.check(consent.Microphone(name, name))
        self.other_name = name
        try:
            recording = Recording(partial(self._open, device), name)
            log.info("recording from another microphone, open after %.0f ms", 1000 * (time.monotonic() - began))
            return recording
        except sd.PortAudioError as err:
            log.warning("cannot open the other microphone: %s", err)
            return None

    def default(self) -> consent.Microphone | None:
        """The one that start_other_recording would use, as last listed."""
        device = self._find_default()
        if device is None:
            return None
        name = sd.query_devices(device)["name"]
        return consent.Microphone(name, name)

    def has_keypad(self) -> bool:
        """Whether the AU05 was there when they were last listed."""
        return self._find() is not None

    def start_recording(self) -> Recording | None:
        for attempt in ("known devices", "fresh devices"):
            if attempt == "fresh devices":
                self._refresh()
            device = self._find()
            if device is None:
                continue
            try:
                log.info("recording from %s", sd.query_devices(device)["name"])
                self.other_name = ""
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

    def _find_default(self) -> int | None:
        for api in sd.query_hostapis():
            if api["name"] == self._system.name:
                return find_default(sd.query_devices(), api)
        return None

    def _find_all(self) -> dict[str, int]:
        for index, api in enumerate(sd.query_hostapis()):
            if api["name"] == self._system.name:
                return find_all(sd.query_devices(), index)
        return {}

    def _refresh(self) -> None:
        """PortAudio lists devices only when it starts, so restart it to see a replugged dongle."""
        if self._source:
            self._source.close()
        sd._terminate()
        sd._initialize()
        self.listed = [consent.Microphone(name, name) for name in sorted(self._find_all(), key=str.casefold)]
