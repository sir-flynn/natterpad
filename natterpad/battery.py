"""Asks the AU05 for its battery level. Sends nothing but that one question.

The message format was worked out by the OpenVibeKey project (MIT licence):
https://github.com/palaemonboy/OpenVibeKey
"""
import struct
from typing import NamedTuple

VENDOR_ID, PRODUCT_ID = 0xFFF1, 0x00DD
USAGE_PAGE = 0xFFFC
REPORT_ID = 0x55
REPORT_SIZE = 64  # the report ID, then 63 bytes
REPLY_SECONDS = 1.0

_QUESTION = bytes((0x01, 0x01, 0x02, 0x01))
_KEY = (0xCAA5BACA, 0xBC2A8A6D, 0xCA5A9EBA, 0x9BB88BCA)
_DELTA, _ROUNDS, _MASK = 0x9E3779B9, 32, 0xFFFFFFFF
_MILLIVOLTS = range(2500, 5001)  # what a lithium battery can plausibly have


class Battery(NamedTuple):
    percent: int
    charging: bool

    def __str__(self) -> str:
        return f"{self.percent}%{', charging' if self.charging else ''}"


def question() -> bytes:
    """The whole report to send, its ID first. The last byte of the encrypted text is not sent."""
    return bytes((REPORT_ID,)) + _encrypt(_QUESTION.ljust(64, b"\0"))[:REPORT_SIZE - 1]


def read_reply(report: bytes) -> Battery | None:
    """The level in this report, or None if it is about something else or makes no sense."""
    if len(report) != REPORT_SIZE or report[0] != REPORT_ID:
        return None
    reply = _decrypt(report[1:])
    if not reply[0] & 0x80 or reply[1:3] != _QUESTION[1:3]:
        return None
    millivolts, percent = struct.unpack_from("<HB", reply, 4)
    charging = reply[10]
    if millivolts not in _MILLIVOLTS or percent > 100 or charging > 1:
        return None
    return Battery(percent, bool(charging))


def _encrypt(data: bytes) -> bytes:
    """TEA, in blocks of eight bytes. A shorter piece at the end is left as it is."""
    return _each_block(data, _encrypt_block)


def _decrypt(data: bytes) -> bytes:
    return _each_block(data, _decrypt_block)


def _each_block(data: bytes, change) -> bytes:
    whole = len(data) - len(data) % 8
    blocks = (struct.pack("<II", *change(*pair)) for pair in struct.iter_unpack("<II", data[:whole]))
    return b"".join(blocks) + data[whole:]


def _encrypt_block(left: int, right: int) -> tuple[int, int]:
    for turn in range(1, _ROUNDS + 1):
        left = (left + _mix(right, turn, _KEY[0], _KEY[1])) & _MASK
        right = (right + _mix(left, turn, _KEY[2], _KEY[3])) & _MASK
    return left, right


def _decrypt_block(left: int, right: int) -> tuple[int, int]:
    for turn in range(_ROUNDS, 0, -1):
        right = (right - _mix(left, turn, _KEY[2], _KEY[3])) & _MASK
        left = (left - _mix(right, turn, _KEY[0], _KEY[1])) & _MASK
    return left, right


def _mix(half: int, turn: int, first: int, second: int) -> int:
    return ((half << 4) + first) ^ (half + turn * _DELTA) ^ ((half >> 5) + second)
