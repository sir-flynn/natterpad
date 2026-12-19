"""Checks an installed copy without a keypad or permissions: libraries, hot keys, and a transcription."""
from ..desktop.self_test import check_installation
from ..settings import keys
from .hotkeys import HotKeys
from .model import load_model


def run_self_test(wav: str, expected: str) -> int:
    """Returns the process exit code. The log says what passed."""
    return check_installation(wav, expected, HotKeys(lambda _action: None, *keys()).register, load_model)
