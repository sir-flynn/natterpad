"""Sets the keypad's lights. The keypad remembers them, so nothing is sent when they are right already."""
import logging
import time
from collections.abc import Callable
from typing import NamedTuple

from .keypad_link import Exchange, pack, unpack
from .settings import UNCHANGED, get
from .settings_watch import watch

log = logging.getLogger(__name__)

_SETTINGS = ("lights", "light-level")
ALL_ON = 1
_MODES = {"off": 0, "on": ALL_ON, "keys": 2}
LEVELS = {"low": 1, "high": 2, "max": 12}  # it stores up to 21, but a real keypad stayed dark at 21
_QUESTION = bytes((0x01, 0x0B, 0x88, 0x01))
_CHANGE = bytes((0x01, 0x0B, 0x88, 0x04))
_RETRY = 30.0  # for a keypad that is asleep or not there


class Lights(NamedTuple):
    mode: int
    level: int  # only used while all of them are on


def wanted() -> Lights | None:
    """None to leave them as they are."""
    if (mode := get("lights")) == UNCHANGED:
        return None
    return Lights(_MODES[mode], LEVELS[get("light-level")])


def ask(exchange: Exchange) -> Lights | None:
    return exchange(pack(_QUESTION), _read)


def _read(report: bytes) -> Lights | None:
    answer = unpack(report, _QUESTION)
    return Lights(*answer[2:4]) if answer else None


def change_level(exchange: Exchange, level: int) -> bool:
    """False without an answer."""
    return _change(exchange, 2, 0, 0, level)


def _change(exchange: Exchange, *payload: int) -> bool:
    message = _CHANGE + bytes(payload)
    return exchange(pack(message), lambda report: unpack(report, message)) is not None


class LightSetter:
    """Follows the settings, between phrases."""

    def __init__(self, exchange: Exchange, busy: Callable[[], bool]) -> None:
        self._exchange = exchange
        self._busy = busy
        self._refused = False
        self._unanswered: tuple[Lights, float] | None = None  # what was wanted, and when to ask again

    def start(self) -> None:
        watch(_SETTINGS, [], self.apply)  # no settings are in use yet, so it begins with a look

    def apply(self) -> bool:
        """False to be called again."""
        lights = wanted()
        if lights is None:
            return True
        if self._busy() or (self._unanswered and self._unanswered[0] == lights
                            and time.monotonic() < self._unanswered[1]):
            return False
        try:
            now = self._set(lights)
        except PermissionError:
            if not self._refused:
                log.warning("not allowed to set the keypad's lights. On Linux, run ./install.sh again to allow it")
            self._refused = True
            now = None
        except OSError as err:  # it was unplugged
            log.debug("the lights can't be set: %s", err)
            now = None
        if now is None:
            if not self._refused and (self._unanswered is None or self._unanswered[0] != lights):
                log.info("the keypad did not answer, so its lights are not set yet")
            self._unanswered = lights, time.monotonic() + _RETRY
            return False
        if self._unanswered:
            log.info("the keypad answered after all")
        self._unanswered = None
        if not _matches(now, lights):
            log.warning("the keypad did not accept the lights setting")
        return True

    def _set(self, lights: Lights) -> Lights | None:
        """The lights as they are afterwards, or None without an answer."""
        now = ask(self._exchange)
        if now is None or _matches(now, lights):
            return now
        if now.mode != lights.mode:
            _change(self._exchange, 1, 0, lights.mode)
        if lights.mode == ALL_ON and now.level != lights.level:
            change_level(self._exchange, lights.level)
        return ask(self._exchange)


def _matches(now: Lights, lights: Lights) -> bool:
    return now.mode == lights.mode and (lights.mode != ALL_ON or now.level == lights.level)
