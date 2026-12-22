"""Makes the keypad's lights brighter while somebody dictates."""
import logging
import threading
import time
from collections.abc import Callable

from .keypad_link import Exchange
from .lights import ALL_ON, LEVELS, Lights, ask, change_level, wanted
from .settings import is_on

log = logging.getLogger(__name__)

_BRIGHT = LEVELS["max"]
_POLL = 0.05
_LINGER = 60.0  # bright for this long after a phrase, as each change may wear out the keypad's memory
_RETRY, _LONGEST_RETRY = 5.0, 60.0  # for a keypad that fell asleep or was unplugged while its lights were bright
_MOST_CHANGES = 3  # to set them back once


class TalkLight:
    """Asks the keypad from a thread of its own, so that it never holds up a phrase."""

    def __init__(self, exchange: Exchange, listening: Callable[[], bool]) -> None:
        self._exchange = exchange
        self._listening = listening
        self._pressed = threading.Event()
        self._changes = 0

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
        if not is_on("talk-light") or normal is None or normal.mode != ALL_ON or normal.level == _BRIGHT \
                or not self._listening():
            return
        self._brighten()
        self._wait_until_unused()
        retry = _RETRY
        while not self._try(lambda: self._set_back((wanted() or normal).level)):
            if self._pressed.wait(retry):
                if self._listening():
                    self._brighten()
                self._wait_until_unused()
                retry = _RETRY
            else:
                retry = min(2 * retry, _LONGEST_RETRY)

    def _brighten(self) -> None:
        self._changes = 0
        if not self._try(lambda: ask(self._exchange) == Lights(ALL_ON, _BRIGHT)
                         or change_level(self._exchange, _BRIGHT)):
            log.info("the keypad did not answer, so its lights did not get brighter")

    def _wait_until_unused(self) -> None:
        while True:
            self._pressed.clear()  # before looking at the key, so that a press after that is never forgotten
            while self._listening():
                time.sleep(_POLL)
            if not self._pressed.wait(_LINGER):
                return

    def _set_back(self, level: int) -> bool:
        """False to try again. Asking first costs the keypad nothing."""
        now = ask(self._exchange)
        if now is None:
            return False
        if now.mode != ALL_ON or now.level == level or self._changes == _MOST_CHANGES:
            return True
        self._changes += 1
        return change_level(self._exchange, level)

    def _try(self, send: Callable[[], bool]) -> bool:
        try:
            return send()
        except PermissionError:
            return True  # LightSetter says so, and trying again won't help
        except OSError as err:  # it was unplugged
            log.debug("the lights can't be set: %s", err)
            return False
