"""The keypad's battery level."""
import struct
from typing import NamedTuple

from .keypad_link import Exchange, pack, unpack

_QUESTION = bytes((0x01, 0x01, 0x02, 0x01))
_MILLIVOLTS = range(2500, 5001)  # what a lithium battery can plausibly have


class Battery(NamedTuple):
    percent: int
    charging: bool

    def __str__(self) -> str:
        return f"{self.percent}%{', charging' if self.charging else ''}"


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
