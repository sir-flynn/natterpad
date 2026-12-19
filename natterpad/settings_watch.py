"""Puts changed settings to use without a restart."""
import logging
import threading
import time
from collections.abc import Callable

from .settings import get

log = logging.getLogger(__name__)

_EVERY = 1.0


def watch(names: tuple[str, ...], apply: Callable[[], bool]) -> None:
    """Call apply after any of these settings changes, and again until it returns True.

    Settings that are read each time they are needed don't have to be watched.
    """
    values = _values(names)
    threading.Thread(target=_watch, args=(names, values, apply), name="settings", daemon=True).start()


def _watch(names: tuple[str, ...], used: list[str], apply: Callable[[], bool]) -> None:
    while True:
        time.sleep(_EVERY)
        used = check(names, used, apply)


def check(names: tuple[str, ...], used: list[str], apply: Callable[[], bool]) -> list[str]:
    """One look. Returns the values now in use."""
    wanted = _values(names)
    if wanted == used:
        return used
    try:
        return wanted if apply() else used
    except Exception:
        log.exception("could not change %s", ", ".join(names))
        return wanted


def _values(names: tuple[str, ...]) -> list[str]:
    return [get(name) for name in names]
