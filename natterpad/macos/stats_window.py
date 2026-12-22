"""The stats, in a window of their own. Used on the main thread only."""
import logging

from AppKit import (
    NSAppearance, NSAppearanceNameDarkAqua, NSApplication, NSBackingStoreBuffered, NSImageView, NSScreen, NSWindow,
    NSWindowStyleMaskClosable, NSWindowStyleMaskTitled,
)

from ..desktop.canvas import Fonts
from ..desktop.stats_image import HEIGHT, WIDTH
from ..desktop.stats_screen import draw_saved
from .picture import to_nsimage

log = logging.getLogger(__name__)

_HELVETICA = "/System/Library/Fonts/HelveticaNeue.ttc"
FONTS = Fonts((_HELVETICA, 0), (_HELVETICA, 1))


class StatsWindow:
    """Opening it again shows the newest figures."""

    def __init__(self) -> None:
        self.window: NSWindow | None = None

    def open(self) -> None:
        """Never raises: on the main thread that would bring up an alert."""
        try:
            self._show()
        except Exception:
            log.exception("the stats could not be shown")

    def _show(self) -> None:
        if self.window is None:
            self.window = _create()
        image, text = draw_saved(FONTS, NSScreen.mainScreen().backingScaleFactor())
        view = NSImageView.imageViewWithImage_(to_nsimage(image, (WIDTH, HEIGHT)))
        view.setAccessibilityLabel_(text)
        self.window.setContentView_(view)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)


def _create() -> NSWindow:
    style = NSWindowStyleMaskTitled | NSWindowStyleMaskClosable
    window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((0, 0), (WIDTH, HEIGHT)), style,
                                                                           NSBackingStoreBuffered, False)
    window.setReleasedWhenClosed_(False)
    window.setTitle_("Natterpad stats")
    window.setAppearance_(NSAppearance.appearanceNamed_(NSAppearanceNameDarkAqua))
    window.center()
    return window
