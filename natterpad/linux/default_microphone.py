"""Finds the microphone that is chosen in the desktop's sound settings."""
import json
import subprocess

from ..consent import Microphone

# A speaker can be the default input too, which would record what it plays, such as the other side of a call.
_MICROPHONES = ("Audio/Source", "Audio/Source/Virtual")  # the second is one with its noise removed, for example


def find_default() -> Microphone | None:
    """None if there is none or it hears a speaker."""
    out = subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout
    try:
        things = json.loads(out)
    except ValueError:
        return None
    name = next((entry["value"].get("name") for thing in things for entry in thing.get("metadata", [])
                 if entry["key"] == "default.audio.source"), None)
    nodes = ((thing.get("info") or {}).get("props") or {} for thing in things
             if thing["type"] == "PipeWire:Interface:Node")
    return next((Microphone(name, node.get("node.description") or name) for node in nodes
                 if node.get("node.name") == name and _is_microphone(node)), None)


def _is_microphone(node: dict) -> bool:
    return node.get("media.class") in _MICROPHONES and node.get("device.class") != "monitor"
