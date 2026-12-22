"""The stats and the settings, in a window. Used on the main thread only."""
import logging
from collections.abc import Callable

from AppKit import (
    NSAppearance, NSAppearanceNameDarkAqua, NSApplication, NSBackingStoreBuffered, NSScreen, NSWindow,
    NSWindowStyleMaskClosable, NSWindowStyleMaskTitled,
)

from ..desktop.canvas import Fonts
from ..desktop.clicks import HEIGHT, WIDTH, Page
from ..desktop.stats_watch import StatsWatch
from .stats_timer import StatsTimer
from .stats_view import StatsView

log = logging.getLogger(__name__)

_HELVETICA = "/System/Library/Fonts/HelveticaNeue.ttc"
FONTS = Fonts((_HELVETICA, 0), (_HELVETICA, 1))


class StatsWindow:
    """It follows the figures while it is open."""

    def __init__(self, open_file: Callable[[str], None]) -> None:
        self._open_file = open_file
        self.window: NSWindow | None = None
        self.timer = StatsTimer.alloc().init()

    def open(self, page: Page = Page.STATS) -> None:
        """Never raises: on the main thread that would bring up an alert."""
        try:
            self._show(page)
        except Exception:
            log.exception("the stats could not be shown")

    def _show(self, page: Page) -> None:
        if self.window is None:
            self.window = _create()
            self.window.setDelegate_(self.timer)
        screen = NSScreen.mainScreen()
        scale, shrunk = screen.backingScaleFactor(), _shrunk(self.window, screen)
        size = WIDTH * shrunk, HEIGHT * shrunk
        if self.window.contentView().frame().size != size:
            self.window.setContentSize_(size)
            self.window.center()
        watch = StatsWatch(FONTS, scale * shrunk, page, self._open_file)
        view = StatsView.alloc().initWithFrame_(((0, 0), size))
        view.fill(watch.draw(), scale, watch.click, watch.key)
        self.window.setContentView_(view)
        self.window.makeFirstResponder_(view)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)
        self.timer.start(lambda: _refresh(view, watch))


def _shrunk(window: NSWindow, screen: NSScreen) -> float:
    """1, or less on a screen that has no room for the whole window beside the menu bar and the Dock."""
    room = window.contentRectForFrameRect_(screen.visibleFrame()).size
    return min(1.0, room.width / WIDTH, room.height / HEIGHT)


def _create() -> NSWindow:
    style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((0, 0), (WIDTH, HEIGHT)), style,
                                                                           NSBackingStoreBuffered, False)
    window.setReleasedWhenClosed_(False)
    window.setTitle_("Natterpad")
    window.setAppearance_(NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua))
    window.center()
    return window


def _refresh(view: StatsView, watch: StatsWatch) -> None:
    """Never raises, like StatsWindow.open."""
    try:
        if screen := watch.newer():
            view.update(screen)
    except Exception as err:  # the last figures can still be read
        log.warning("the new stats could not be shown: %s", type(err).__name__)
