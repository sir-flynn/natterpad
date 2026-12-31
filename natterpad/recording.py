"""One push-to-talk utterance, whichever way the platform captures it."""
import os
import threading
import time
from collections.abc import Callable
from typing import Protocol

import numpy as np

from .config import MAX_RECORDING_SECONDS, OTHER_MAX_RECORDING_SECONDS, SAMPLE_RATE, TAIL_SECONDS
from .cuts import Cut
from .popup import Card
from .writing_style import Style


class AudioSource(Protocol):
    """An open microphone that feeds 16 kHz mono 16-bit PCM to the recording."""

    def close(self) -> None: ...


def _floats(pcm: bytes) -> np.ndarray:
    return np.frombuffer(pcm, dtype=np.int16, count=len(pcm) // 2).astype(np.float32) / 32768.0


class _Sound:
    """What has been heard. The microphone knows only this, so it can't keep a whole phrase in memory."""

    def __init__(self) -> None:
        self._pcm = bytearray()
        self._lock = threading.Lock()

    def add(self, chunk: bytes) -> None:
        with self._lock:
            self._pcm.extend(chunk)

    def samples(self) -> np.ndarray:
        with self._lock:
            data = bytes(self._pcm)
        return _floats(data)

    def newest(self, seconds: float) -> np.ndarray:
        with self._lock:
            whole = len(self._pcm) // 2 * 2
            data = bytes(self._pcm[max(0, whole - 2 * int(seconds * SAMPLE_RATE)):whole])
        return _floats(data)


class Recording:
    """One push-to-talk utterance. Raw PCM is readable while the key is still held."""

    def __init__(self, open_source: Callable[[Callable[[bytes], None]], AudioSource],
                 other_microphone: str = "") -> None:
        """other_microphone is the name of the one that is used, if it isn't the keypad's."""
        self.keypad = not other_microphone
        self.other_microphone = other_microphone  # only to show, as it can hold a person's name
        self.by_keyboard = False  # started with the key on the keyboard, whichever microphone hears it
        self.pressed_at = time.monotonic()
        self.released_at = 0.0
        self.text = ""  # what the phrase should show
        self.fallback = ""  # the same without corrections, for when deleting is unsafe
        self.screen = ""  # what has been typed of it
        self.opening = ""  # its first word as written in the middle of a sentence, if that differs
        self.style: Style | None = None  # how the user writes where it is typed, if that is known
        self.plain = ""  # how it would read without that style, once it was used
        self.card: Card = ()  # what the pop-up shows of it
        self.ready_at = 0.0  # when it was corrected and next to be typed, if it is shown in the pop-up
        self.expires_at = 0.0  # when to stop waiting for its window, if it is shown in the pop-up
        self.started_at = 0.0  # when its first word was typed, if it is shown in the pop-up
        self.typed_at = 0.0
        self.retyped = 0  # characters deleted by corrections
        self.cuts: list[Cut] = []
        self.window: str | None = None  # focused when the key was pressed
        self.unplaced = False  # that could not be found out, so it will not be typed
        self.wait_reason: str | None = None  # why it can't be typed yet, if the window is the reason
        self.wait_began = 0.0  # when that became the reason
        self.waiting: str | None = None  # the last reason that lasted long enough to tell the user
        self.away_at = 0.0  # last time another window was focused
        self.disturbed = False  # another key may have moved the cursor or sent the text
        self.add_space = False  # end it with a space all the same
        self.confirm = False  # press Enter once it has been typed
        self.cut_off = False  # words are lost from it, or from one before it, so Enter must not send it
        self.complete = False  # nothing more will be typed for it
        self._aborted = False
        self._stopped = False
        self._released = threading.Event()
        self._sound = _Sound()
        self._stop_lock = threading.Lock()
        self._release_lock = threading.Lock()
        self._source = open_source(self._sound.add)
        self._limit = self._after(MAX_RECORDING_SECONDS if self.keypad else OTHER_MAX_RECORDING_SECONDS, self.release)

    @staticmethod
    def _after(seconds: float, action: Callable[[], None]) -> threading.Timer:
        timer = threading.Timer(seconds, action)
        timer.daemon = True
        timer.start()
        return timer

    @property
    def aborted(self) -> bool:
        return self._aborted

    @property
    def released(self) -> bool:
        return self._released.is_set()

    @property
    def said(self) -> str:
        """What has been typed of it, without what only the user's writing style added."""
        return os.path.commonprefix([self.screen, self.plain]) if self.plain else self.screen

    def samples(self) -> np.ndarray:
        return self._sound.samples()

    def newest(self, seconds: float) -> np.ndarray:
        """The end of what has been heard so far."""
        return self._sound.newest(seconds)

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
        del self._limit  # it refers back to this phrase, which would keep both in memory
        self._after(TAIL_SECONDS, self.stop)

    def stop(self) -> None:
        with self._stop_lock:
            if self._stopped:
                return
            self._stopped = True
            self._source.close()

    def abort(self) -> None:
        """Stop a recording that should not be transcribed."""
        self._aborted = True
        self.release()
        self.stop()
