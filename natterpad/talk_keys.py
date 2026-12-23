"""The two keys that can start a phrase. The key also decides which microphone hears it."""
import threading
from enum import Enum, auto

from .sessions import Sessions


class TalkKey(Enum):
    KEYPAD = auto()  # only ever hears the AU05
    KEYBOARD = auto()  # hears the computer's own microphone, and does nothing until the user has chosen it


class TalkKeys:
    """While one key is held the other does nothing, so only the key that started a phrase can end it."""

    def __init__(self) -> None:
        self.used = TalkKey.KEYPAD  # started the phrase, or the last one
        self._lock = threading.Lock()  # the keys may be watched by different threads

    def press(self, key: TalkKey, session: Sessions) -> bool:
        """False if the other key is held."""
        with self._lock:
            if session.listening and key is not self.used:
                return False
            self.used = key
            session.press()
            return True

    def release(self, key: TalkKey, session: Sessions) -> bool:
        """False if this key didn't start the phrase."""
        with self._lock:
            if key is not self.used:
                return False
            session.release()
            return True
