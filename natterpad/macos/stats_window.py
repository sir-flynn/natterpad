"""The stats, in a window of their own. Used on the main thread only."""
import logging

from AppKit import (
    NSAppearance, NSAppearanceNameDarkAqua, NSApplication, NSBackingStoreBuffered, NSScreen, NSWindow,
    NSWindowStyleMaskClosable, NSWindowStyleMaskTitled,
)

from ..desktop.canvas import Fonts
from ..desktop.stats_image import HEIGHT, WIDTH
from ..desktop.stats_watch import StatsWatch
from .stats_timer import StatsTimer
from .stats_view import StatsView

log = logging.getLogger(__name__)

_HELVETICA = "/System/Library/Fonts/HelveticaNeue.ttc"
FONTS = Fonts((_HELVETICA, 0), (_HELVETICA, 1))


class StatsWindow:
    """It follows the figures while it is open."""

    def __init__(self) -> None:
        self.window: NSWindow | None = None
        self.timer = StatsTimer.alloc().init()

    def open(self) -> None:
        """Never raises: on the main thread that would bring up an alert."""
        try:
            self._show()
        except Exception:
            log.exception("the stats could not be shown")

    def _show(self) -> None:
        if self.window is None:
            self.window = _create()
            self.window.setDelegate_(self.timer)
        scale = NSScreen.mainScreen().backingScaleFactor()
        watch = StatsWatch(FONTS, scale)
        view = StatsView.alloc().initWithFrame_(((0, 0), (WIDTH, HEIGHT)))
        view.fill(watch.draw(), scale)
        self.window.setContentView_(view)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)
        self.timer.start(lambda: _refresh(view, watch))


def _create() -> NSWindow:
    style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((0, 0), (WIDTH, HEIGHT)), style,
                                                                           NSBackingStoreBuffered, False)
    window.setReleasedWhenClosed_(False)
    window.setTitle_("Natterpad stats")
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
