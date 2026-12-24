"""Finds the microphones, and which one is chosen in the desktop's sound settings."""
import json
import subprocess

from ..consent import Microphone

# A speaker can be the default input too, which would record what it plays, such as the other side of a call.
_MICROPHONES = ("Audio/Source", "Audio/Source/Virtual")  # the second is one with its noise removed, for example


def find_default() -> Microphone | None:
    """None if there is none or it hears a speaker."""
    things = _dump()
    name = next((entry["value"].get("name") for thing in things for entry in thing.get("metadata", [])
                 if entry["key"] == "default.audio.source"), None)
    return next((microphone for microphone in _microphones(things) if microphone.id == name), None)


def find_all() -> list[Microphone]:
    return sorted(_microphones(_dump()), key=lambda microphone: microphone.name.casefold())


def _dump() -> list[dict]:
    """Nothing if PipeWire doesn't answer."""
    try:
        return json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return []


def _microphones(things: list[dict]) -> list[Microphone]:
    nodes = ((thing.get("info") or {}).get("props") or {} for thing in things
             if thing["type"] == "PipeWire:Interface:Node")
    return [Microphone(name, node.get("node.description") or name) for node in nodes
            if (name := node.get("node.name")) and _is_microphone(node)]


def _is_microphone(node: dict) -> bool:
    return node.get("media.class") in _MICROPHONES and node.get("device.class") != "monitor"
