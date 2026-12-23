"""Asks somebody without a Vibe Key, once, whether to use another microphone."""
import logging
from collections.abc import Callable

from .. import consent
from ..desktop.clicks import Page
from . import programs
from .default_microphone import find_default
from .keypad_link import is_connected

log = logging.getLogger(__name__)


def ask_once(tell: Callable[[str], None]) -> None:
    """In the window, or where that can't be shown, tell shows how to say yes in a terminal."""
    if is_connected():
        consent.note_keypad()
        return
    microphone = find_default()
    if not microphone or not consent.offer(microphone):
        return
    try:
        if programs.has_window():
            programs.open_window(Page.QUESTION, "")
            return
    except OSError as err:
        log.warning("the question could not be shown: %s", err)
    tell(f"No Vibe Key found. To use {consent.shorten(microphone.name)} while you hold {consent.suggested_key()}, "
         f"run: natterpad settings set keyboard-key {consent.suggested_key()}")
