"""What is in the stats window: the picture, and the details of whatever the pointer is over."""
import logging

import objc
from AppKit import (
    NSImageView, NSTrackingActiveInKeyWindow, NSTrackingArea, NSTrackingInVisibleRect, NSTrackingMouseEnteredAndExited,
    NSTrackingMouseMoved, NSView,
)
from PIL import Image

from ..desktop.stats_screen import StatsScreen
from ..desktop.stats_tips import Tip, find_tip
from .picture import to_nsimage

log = logging.getLogger(__name__)


class StatsView(NSView):
    """Measures from the top left, like the picture does. scale is how many pixels there are to a point."""

    @objc.python_method
    def fill(self, screen: StatsScreen, scale: float) -> None:
        self._tips, self._scale = screen.tips, scale
        self._shown: Tip | None = None
        base = _image_view(screen.picture, scale)
        base.setAccessibilityLabel_(screen.text)
        self.addSubview_(base)
        self.details = NSImageView.alloc().init()
        self.details.setHidden_(True)
        self.addSubview_(self.details)
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), NSTrackingMouseMoved | NSTrackingMouseEnteredAndExited | NSTrackingActiveInKeyWindow
            | NSTrackingInVisibleRect, self, None))

    def isFlipped(self) -> bool:
        return True

    def mouseMoved_(self, event) -> None:
        point = self.convertPoint_fromView_(event.locationInWindow(), None)
        self.show(find_tip(self._tips, point.x * self._scale, point.y * self._scale))

    def mouseExited_(self, _event) -> None:
        self.show(None)

    @objc.python_method
    def show(self, tip: Tip | None) -> None:
        """Never raises: on the main thread that would bring up an alert."""
        if tip is self._shown:
            return
        self._shown = tip
        try:
            self._show_details(tip)
        except Exception:
            log.exception("the details could not be shown")

    @objc.python_method
    def _show_details(self, tip: Tip | None) -> None:
        self.details.setHidden_(True)
        if tip:
            size = _points(tip.picture, self._scale)
            self.details.setImage_(to_nsimage(tip.picture, size))
            self.details.setFrame_(((tip.corner[0] / self._scale, tip.corner[1] / self._scale), size))
            self.details.setHidden_(False)


def _image_view(picture: Image.Image, scale: float) -> NSImageView:
    size = _points(picture, scale)
    view = NSImageView.imageViewWithImage_(to_nsimage(picture, size))
    view.setFrame_(((0, 0), size))
    return view


def _points(picture: Image.Image, scale: float) -> tuple[float, float]:
    return picture.width / scale, picture.height / scale
