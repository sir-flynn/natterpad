"""The messages that the AU05's settings interface understands. Each platform sends them in its own way.

The format was worked out by the OpenVibeKey project (MIT licence):
https://github.com/palaemonboy/OpenVibeKey
"""
import struct
from collections.abc import Callable
from typing import Protocol, TypeVar

VENDOR_ID, PRODUCT_ID = 0xFFF1, 0x00DD
USAGE_PAGE = 0xFFFC
REPORT_ID = 0x55
REPORT_SIZE = 64  # the report ID, then 63 bytes
REPLY_SECONDS = 1.0

_KEY = (0xCAA5BACA, 0xBC2A8A6D, 0xCA5A9EBA, 0x9BB88BCA)
_DELTA, _ROUNDS, _MASK = 0x9E3779B9, 32, 0xFFFFFFFF
_ANSWER = 0x80  # set in the first byte of everything the keypad sends back

Answer = TypeVar("Answer")


class Exchange(Protocol):
    def __call__(self, report: bytes, read: Callable[[bytes], Answer | None]) -> Answer | None:
        """Send a report, and return what `read` makes of the first answer that it accepts.

        None if there is none, as when the keypad is asleep. Raises OSError without access.
        """


def pack(message: bytes) -> bytes:
    """The whole report to send, its ID first. The last byte of the encrypted text is not sent."""
    return bytes((REPORT_ID,)) + _encrypt(message.ljust(64, b"\0"))[:REPORT_SIZE - 1]


def unpack(report: bytes, message: bytes) -> bytes | None:
    """The answer to this message without its header, or None if the report is about something else."""
    if len(report) != REPORT_SIZE or report[0] != REPORT_ID:
        return None
    answer = _decrypt(report[1:])
    if not answer[0] & _ANSWER or answer[1:3] != message[1:3] or answer[3] & 0x0F != message[3]:
        return None
    return answer[4:]


def _encrypt(data: bytes) -> bytes:
    """TEA, in blocks of eight bytes. A shorter piece at the end is left as it is."""
    return _each_block(data, _encrypt_block)


def _decrypt(data: bytes) -> bytes:
    return _each_block(data, _decrypt_block)


def _each_block(data: bytes, change: Callable[[int, int], tuple[int, int]]) -> bytes:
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
