"""Dictation in whichever way the `display` setting says."""
import threading
import time
from collections.abc import Callable

from .dictation import Dictation
from .popup_session import PopupDictation
from .settings import get
from .trail import Move

_POLL = 0.1


class Sessions:
    """Passes each key on to the session in use, which can only change between phrases."""

    def __init__(self, live: Dictation, popup: PopupDictation | None = None,
                 popup_works: Callable[[], bool] = lambda: True) -> None:
        self.current = live
        self._live = live
        self._popup = popup
        self._popup_works = popup_works
        self._pressed = live  # took the last key press, so the release is for it too
        self._paused = False
        self._lock = threading.Lock()  # held while a phrase starts or the session changes
        self.choose()

    def choose(self) -> bool:
        """Follow the setting. False if a phrase is in the way, so that it is tried again."""
        wanted = self._popup if self._popup and get("display") == "popup" and self._popup_works() else self._live
        with self._lock:
            if self.current.busy:
                return False
            self.current = wanted
            return True

    def use_stale_seconds(self, seconds: float) -> None:
        for session in filter(None, (self._live, self._popup)):
            session.stale_seconds = seconds

    def wait_until_idle(self) -> None:
        while self.busy:
            time.sleep(_POLL)

    def pause(self) -> bool:
        """Let no phrase start, as an update is about to stop Natterpad. False if one is in the way."""
        with self._lock:
            self._paused = not self.current.busy
            return self._paused

    def resume(self) -> None:
        self._paused = False

    @property
    def busy(self) -> bool:
        return self.current.busy

    @property
    def listening(self) -> bool:
        return self.current.listening

    def show_again(self) -> bool:
        return self.current.show_again()

    def press(self) -> None:
        with self._lock:
            if self._paused:
                return
            self._pressed = self.current
            self._pressed.press()

    def release(self) -> None:
        self._pressed.release()

    def cancel(self) -> None:
        self.current.cancel()

    def confirm(self) -> bool:
        return self.current.confirm()

    def holds_enter(self) -> bool:
        return self.current.holds_enter()

    def disturb(self, add_space: bool = False, send: Callable[[], None] | None = None,
                move: Move | None = None) -> None:
        self.current.disturb(add_space, send, move)

    def between_keys(self, send: Callable[[], None], wait: float) -> bool:
        return self.current.between_keys(send, wait)
