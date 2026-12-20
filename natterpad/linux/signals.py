"""Keeps Ctrl+C, a closed terminal and the like from stopping a step that has to be finished."""
import contextlib
import signal
from collections.abc import Iterator

ENDINGS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)


class Interrupts:
    """Turns them into one KeyboardInterrupt, until the process ends. Any after that are ignored.

    After hold(), they wait for the next step that is inside allowed(). Ctrl+Z does nothing, as it
    would leave dictation paused.
    """

    def __init__(self) -> None:
        self._allowed = True
        self._came = False
        for ending in ENDINGS:
            signal.signal(ending, self._handle)
        signal.signal(signal.SIGTSTP, signal.SIG_IGN)

    def hold(self) -> None:
        self._allowed = False

    @contextlib.contextmanager
    def allowed(self) -> Iterator[None]:
        self._allowed = True
        try:
            if self._came:
                raise KeyboardInterrupt
            yield
        finally:
            self._allowed = False

    def _handle(self, *_signal: object) -> None:
        self._came = True
        if self._allowed:
            self._allowed = False
            raise KeyboardInterrupt


@contextlib.contextmanager
def ignored() -> Iterator[None]:
    """For programs started meanwhile too."""
    before = {ending: signal.signal(ending, signal.SIG_IGN) for ending in ENDINGS}
    try:
        yield
    finally:
        for ending, old in before.items():
            signal.signal(ending, old)


@contextlib.contextmanager
def held_back() -> Iterator[None]:
    """For a moment that must not be cut in two. One that comes meanwhile is dealt with at the end.

    Those that are ignored stay so, as a program started meanwhile takes that over.
    """
    came: list[int] = []
    before = {ending: handler for ending in ENDINGS if callable(handler := signal.getsignal(ending))}
    for ending in before:
        signal.signal(ending, lambda number, _frame: came.append(number))
    try:
        yield
    finally:
        for ending, handler in before.items():
            signal.signal(ending, handler)
    for number in came:
        before[number](number, None)
