"""Finds the AU05 among the audio devices. Holds no audio calls, so it can be tested anywhere."""
import re
from collections.abc import Iterable, Mapping

MICROPHONE = r"\bAU05\b"


def find_input(devices: Iterable[Mapping], host_api: int, pattern: str) -> int | None:
    """The index of the matching microphone, never another one."""
    for device in devices:
        if (device["hostapi"] == host_api and device["max_input_channels"] > 0
                and re.search(pattern, device["name"]) and "loopback" not in device["name"].lower()):
            return device["index"]
    return None
