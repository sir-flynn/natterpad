"""The keypad's battery level."""
import struct
from typing import NamedTuple

from .keypad_link import Exchange, pack, unpack

_QUESTION = bytes((0x01, 0x01, 0x02, 0x01))
_MILLIVOLTS = range(2500, 5001)  # what a lithium battery can plausibly have
LOW, NEARLY_EMPTY = 10, 5  # percent


class Battery(NamedTuple):
    percent: int
    charging: bool
    minutes: int | None = None  # until it is full, if that is known

    def __str__(self) -> str:
        if not self.charging:
            return f"{self.percent}%"
        return f"{self.percent}%, charging{f', full in about {self.time_left}' if self.time_left else ''}"

    @property
    def low(self) -> bool:
        return self.percent <= LOW and not self.charging

    @property
    def nearly_empty(self) -> bool:
        return self.percent <= NEARLY_EMPTY and not self.charging

    @property
    def time_left(self) -> str:
        """Until it is full, such as "1h 20m". Empty if that isn't known, or if it is full."""
        if not self.charging or not self.minutes:
            return ""
        hours, minutes = divmod(max(5, 5 * round(self.minutes / 5)), 60)  # it is an estimate
        return " ".join([*([f"{hours}h"] if hours else []), *([f"{minutes}m"] if minutes else [])])


def ask(exchange: Exchange) -> Battery | None:
    return exchange(pack(_QUESTION), read_reply)


def read_reply(report: bytes) -> Battery | None:
    """The level in this report, or None if it is about something else or makes no sense."""
    reply = unpack(report, _QUESTION)
    if reply is None:
        return None
    millivolts, percent = struct.unpack_from("<HB", reply)
    charging = reply[6]
    if millivolts not in _MILLIVOLTS or percent > 100 or charging > 1:
        return None
    return Battery(percent, bool(charging))
