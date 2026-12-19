"""A dictation session that copes with apps which are too busy to say which window is in use."""
import time

from ..dictation import Dictation
from ..recording import Recording

_PATIENCE = 1.0  # some apps never say, so after this long the app itself has to do
_RETRY = 0.1


class MacDictation(Dictation):
    """Words wait until the phrase's place is known, so they never land in another app.

    rec.window may be "PID:", which stands for every window of that app.
    """

    def _note_window(self, rec: Recording) -> None:
        deadline = time.monotonic() + _PATIENCE
        app = self._focus.app()
        while rec in self._phrases():
            window = self._focus.window()
            if window is not None and (app is None or window.startswith(f"{app}:") or not window[0].isdigit()):
                rec.window = window
                return
            if app is not None and time.monotonic() > deadline:
                rec.window = f"{app}:"
                return
            time.sleep(_RETRY)
            app = app or self._focus.app()

    def _elsewhere(self, rec: Recording) -> bool:
        if rec.window is None:
            return True
        if rec.window.endswith(":"):
            return not (self._focus.window() or f"{self._focus.app()}:").startswith(rec.window)
        return super()._elsewhere(rec)
