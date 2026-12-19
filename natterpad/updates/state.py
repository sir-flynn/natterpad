"""Remembers when GitHub was last asked, and which version the user has been told about."""
import json
import os
from typing import NamedTuple

from ..config import STATS_FILE
from ..version import Version, parse

_FILE = STATS_FILE.with_name("updates.json")


class State(NamedTuple):
    checked: float = 0.0  # time.time()
    told: Version | None = None


def load() -> State:
    """Starts again if the file is missing or damaged."""
    try:
        data = json.loads(_FILE.read_text(encoding="utf-8"))
        return State(float(data["checked"]), parse(data["told"]) if data["told"] else None)
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return State()


def save(state: State) -> None:
    _FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = _FILE.with_suffix(".tmp")
    told = str(state.told) if state.told else None
    temporary.write_text(json.dumps({"checked": state.checked, "told": told}) + "\n", encoding="utf-8")
    os.replace(temporary, _FILE)
