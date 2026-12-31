"""What a web page calls the text box in use, such as "Type a message to Mum". Never what is in it.

It can hold a person's name, so it is not kept or logged.
"""
import json
import logging
import select
import subprocess
import threading
import time
from collections.abc import Callable

log = logging.getLogger(__name__)

_SECONDS = 0.15  # the user waits for this while a phrase is typed


class TextBox:
    """Asks a lookup process, which is started at the first question.

    A slow answer counts as unknown, and the process goes on. A browser needs longer only when it is first asked,
    and starting the process again would take longer still.
    """

    def __init__(self, start: Callable[[], subprocess.Popen]) -> None:
        self._start = start
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._is_late = False  # an answer is still to come, for a question that nobody waits for any more

    def name(self) -> str:
        """Empty if that isn't certain."""
        until = time.monotonic() + _SECONDS
        if not self._lock.acquire(timeout=_SECONDS):
            return ""
        try:
            return self._ask(until)
        except (OSError, ValueError) as err:
            log.warning("text box lookup failed: %s", type(err).__name__)  # its text could hold the name
            self._stop()
            return ""
        finally:
            self._lock.release()

    def _ask(self, until: float) -> str:
        if self._proc is None:
            self._proc = self._start()
        if self._is_late and self._answer(until) is None:
            return ""
        self._proc.stdin.write("box\n")
        self._is_late = True
        return self._answer(until) or ""

    def _answer(self, until: float) -> str | None:
        """None if it takes too long."""
        ready, _, _ = select.select([self._proc.stdout], [], [], max(0, until - time.monotonic()))
        if not ready:
            return None
        *_, name = json.loads(self._proc.stdout.readline())
        self._is_late = False
        return name

    def _stop(self) -> None:
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None
        self._is_late = False
