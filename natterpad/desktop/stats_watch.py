"""Keeps an open stats window up to date."""
import logging
import threading
import time
from datetime import date

from ..config import STATS_FILE
from .canvas import Fonts
from .stats_screen import StatsScreen, draw_saved

log = logging.getLogger(__name__)

CHECK_SECONDS = 0.25


def saved_state() -> list:
    """Differs whenever the window would. The file is replaced each time that it is saved, so it is never read here."""
    today = date.today().isoformat()
    try:
        file = STATS_FILE.stat()
    except OSError:  # nothing was counted yet, or it was reset
        return [today]
    return [today, file.st_ino, file.st_mtime_ns, file.st_size]


class StatsWatch:
    """For one window, and used by the thread that this belongs to. It ends when that no longer asks."""

    def __init__(self, fonts: Fonts, scale: float) -> None:
        self._fonts, self._scale = fonts, scale
        self._seen: list | None = None
        self._drawing: threading.Thread | None = None
        self._drawn: StatsScreen | None = None

    def draw(self) -> StatsScreen:
        self._seen = saved_state()  # first, so that a phrase saved during the drawing is noticed afterwards
        return draw_saved(self._fonts, self._scale)

    def newer(self) -> StatsScreen | None:
        """To be asked every CHECK_SECONDS. Drawing can take half a second, so it never waits for that."""
        if self._drawing and self._drawing.is_alive():
            return None
        drawn, self._drawn = self._drawn, None
        if not drawn and saved_state() != self._seen:
            self._drawing = threading.Thread(target=self._draw_again, name="stats-drawing", daemon=True)
            self._drawing.start()
        return drawn

    def _draw_again(self) -> None:
        """Tried twice, as Windows says for a moment that a file which is being replaced is in use."""
        for last_try in (False, True):
            try:
                self._drawn = self.draw()
                return
            except Exception as err:
                if last_try:  # the window keeps what it has until the next phrase
                    log.warning("the stats could not be drawn again: %s", type(err).__name__)
                else:
                    time.sleep(CHECK_SECONDS)
