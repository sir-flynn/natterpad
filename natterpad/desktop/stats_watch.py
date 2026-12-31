"""Keeps the open window up to date."""
import logging
import threading
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

from .. import microphones
from ..config import LIVE_FILE, STATS_FILE
from ..consent import microphone_file
from ..open_questions import STORES
from ..settings import settings_file
from .canvas import Fonts
from .clicks import Page, find_click
from .pages import Screen, draw_page, perform

log = logging.getLogger(__name__)

CHECK_SECONDS = 0.25
ENTER, ESCAPE, BACKSPACE = "\r", "\x1b", "\b"
_DIGITS = 3
_AGAIN = 1.0  # seconds in which the second half of a double click arrives


def watched_files(page: Page) -> list[Path]:
    return [STATS_FILE, *((LIVE_FILE,) if page is Page.STATS
                          else (settings_file(), microphone_file(), *(store.file() for store in STORES)))]


def saved_state(page: Page) -> list:
    """Differs whenever the window would. The files are replaced each time that they are saved, so none is read."""
    return [date.today().isoformat(), *map(_state, watched_files(page))]


def _state(path: Path) -> list[int]:
    try:
        file = path.stat()
    except OSError:  # nothing was saved yet, or it was reset
        return []
    return [file.st_ino, file.st_mtime_ns, file.st_size]


class StatsWatch:
    """For one window, and used by the thread that this belongs to. It ends when that no longer asks."""

    def __init__(self, fonts: Fonts, scale: float, page: Page, open_file: Callable[[str], None]) -> None:
        self._fonts, self._scale, self._page, self._open_file = fonts, scale, page, open_file
        self._problem = ""
        self._typed: str | None = None  # so far, after a click on a number
        self._opened = -_AGAIN  # when a file or terminal was, last
        self._shown: Screen | None = None
        self._seen: list | None = None
        self._drawing: threading.Thread | None = None
        self._drawn: Screen | None = None

    def draw(self) -> Screen:
        self._seen = self._state()  # first, so that a phrase saved during the drawing is noticed afterwards
        screen = draw_page(self._page, self._fonts, self._scale, self._problem, self._typed)
        self._shown = self._shown or screen
        return screen

    def click(self, x: float, y: float) -> None:
        """In pixels of the picture. What it changes is there with the next newer(). Never raises."""
        if self._typed is not None:
            self.key(ENTER)
        found = find_click(self._shown.clicks, x, y) if self._shown else None
        if not found:
            return
        kind, *rest = found.action
        if kind == "open":
            last, self._opened = self._opened, time.monotonic()
            if self._opened - last < _AGAIN:
                return
        if kind == "page":
            self._page, self._problem = Page(rest[0]), ""
            if self._page is Page.MICROPHONES:
                microphones.look()
        elif kind == "ask":
            self._typed, self._problem = "", ""
        else:
            self._problem = perform(found.action, self._open_file)
        self._seen = None

    def key(self, key: str) -> bool:
        """A digit, or one of the three keys above. False if nothing is being typed here. Never raises."""
        if self._typed is None:
            return False
        if key == BACKSPACE:
            self._typed = self._typed[:-1]
        elif key in (ENTER, ESCAPE):
            typed, self._typed = self._typed, None
            if key == ENTER and typed:
                self._problem = perform(("typing", typed), self._open_file)
        elif key.isdecimal():
            self._typed = (self._typed + key)[:_DIGITS]
        self._seen = None
        return True

    def newer(self) -> Screen | None:
        """To be asked every CHECK_SECONDS. Drawing can take half a second, so it never waits for that."""
        if self._drawing and self._drawing.is_alive():
            return None
        drawn, self._drawn = self._drawn, None
        self._shown = drawn or self._shown
        if not drawn and self._state() != self._seen:
            self._drawing = threading.Thread(target=self._draw_again, name="stats-drawing", daemon=True)
            self._drawing.start()
        return drawn

    def _state(self) -> list:
        return [*saved_state(self._page), *(microphones.present() if self._page is Page.MICROPHONES else ())]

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
