"""Checks an installed copy without a keypad: libraries, keyboard hook, and a transcription."""
from ..desktop.self_test import check_installation
from ..settings import keys
from .key_filter import KeyFilter
from .keyboard_hook import KeyboardHook
from .model import load_model


def run_self_test(wav: str, expected: str) -> int:
    """Returns the process exit code. The log says what passed."""
    hook = KeyboardHook(KeyFilter(lambda _action: None, *keys(), lambda: False))
    return check_installation(wav, expected, hook.start, load_model)
