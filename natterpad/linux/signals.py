"""Keeps Ctrl+C, a closed terminal and the like from stopping a step that has to be finished."""
import contextlib
import signal
from collections.abc import Iterator

ENDINGS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


def raise_for_endings() -> None:
    """Each of them raises KeyboardInterrupt, and Ctrl+Z does nothing, as it would leave dictation paused."""
    for ending in ENDINGS:
        signal.signal(ending, signal.default_int_handler)
    signal.signal(signal.SIGTSTP, signal.SIG_IGN)


@contextlib.contextmanager
def held_back() -> Iterator[None]:
    """Raises KeyboardInterrupt only once the step is done."""
    came = []
    with _handling(lambda *_signal: came.append(True)):
        yield
    if came:
        raise KeyboardInterrupt


@contextlib.contextmanager
def ignored() -> Iterator[None]:
    """For programs started meanwhile too."""
    with _handling(signal.SIG_IGN):
        yield


@contextlib.contextmanager
def _handling(handler) -> Iterator[None]:
    before = {ending: signal.signal(ending, handler) for ending in ENDINGS}
    try:
        yield
    finally:
        for ending, old in before.items():
            signal.signal(ending, old)
