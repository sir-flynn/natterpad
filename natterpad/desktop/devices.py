"""Finds the AU05, or another microphone, among the audio devices.

Holds no audio calls, so it can be tested anywhere.
"""
import re
from collections.abc import Iterable, Mapping

MICROPHONE = r"\bAU05\b"
# These hear what the speakers or another program plays, such as the other side of a call. The system doesn't mark
# them, so they are known only by the names that sound cards and common tools give them.
_PLAYBACK = re.compile(r"loopback|stereo ?mi[xs]|mixage st|mezcla est|missaggio st|mixagem est|what u hear|wave out"
                       r"|cable output|voicemeeter|blackhole|soundflower", re.IGNORECASE)


def find_input(devices: Iterable[Mapping], host_api: int, pattern: str) -> int | None:
    """The index of the matching microphone, never another one."""
    for device in devices:
        if (device["hostapi"] == host_api and device["max_input_channels"] > 0
                and re.search(pattern, device["name"]) and "loopback" not in device["name"].lower()):
            return device["index"]
    return None


def find_all(devices: Iterable[Mapping], host_api: int) -> dict[str, int]:
    """The index of each microphone by its name. Of two with the same name it is the first."""
    found: dict[str, int] = {}
    for device in devices:
        if (device["hostapi"] == host_api and device["max_input_channels"] > 0
                and not _PLAYBACK.search(device["name"])):
            found.setdefault(device["name"], device["index"])
    return found


def find_default(devices: Iterable[Mapping], host_api: Mapping) -> int | None:
    """The index of the microphone that is chosen in the system's own settings."""
    for device in devices:
        if device["index"] == host_api["default_input_device"] and device["max_input_channels"] > 0:
            return None if _PLAYBACK.search(device["name"]) else device["index"]
    return None
