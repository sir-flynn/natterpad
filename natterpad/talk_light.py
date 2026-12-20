"""Makes the keypad's lights brighter while somebody talks."""
import logging
import threading
import time
from collections.abc import Callable

from .keypad_link import Exchange
from .lights import ALL_ON, Lights, change_level, wanted
from .settings import is_on

log = logging.getLogger(__name__)

_BRIGHT = 12  # far brighter than the two everyday levels, on a real keypad
_POLL = 0.05
_RETRY = 5.0  # for a keypad that fell asleep or was unplugged while its lights were bright


class TalkLight:
    """Asks the keypad from a thread of its own, so that it never holds up a phrase."""

    def __init__(self, exchange: Exchange, listening: Callable[[], bool]) -> None:
        self._exchange = exchange
        self._listening = listening
        self._pressed = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, name="talk light", daemon=True).start()

    def pressed(self) -> None:
        """The talk key went down."""
        self._pressed.set()

    def _run(self) -> None:
        while True:
            self._pressed.wait()
            try:
                self._follow()
            except Exception:
                log.exception("the lights could not follow the voice")

    def _follow(self) -> None:
        """From one press until the lights are back to normal."""
        self._pressed.clear()
        normal = wanted()
        if not is_on("talk-light") or normal is None or normal.mode != ALL_ON or not self._listening():
            return
        self._set(_BRIGHT)  # even without an answer it may have worked, so they are always set back
        while True:
            while self._listening():
                time.sleep(_POLL)
            self._pressed.clear()
            if self._set(self._normal_now(normal)):
                return
            if self._pressed.wait(_RETRY) and self._listening():
                self._set(_BRIGHT)

    def _normal_now(self, before: Lights) -> int:
        return (wanted() or before).level

    def _set(self, level: int) -> bool:
        try:
            return change_level(self._exchange, level)
        except PermissionError:
            return True  # LightSetter says so, and trying again won't help
        except OSError as err:  # it was unplugged
            log.debug("the lights can't be set: %s", err)
            return False
