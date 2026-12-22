"""What is in the stats window: the picture, and the details of whatever the pointer is over."""
import logging
from collections.abc import Callable

import objc
from AppKit import (
    NSImageView, NSTrackingActiveInKeyWindow, NSTrackingArea, NSTrackingInVisibleRect, NSTrackingMouseEnteredAndExited,
    NSTrackingMouseMoved, NSView,
)
from PIL import Image

from ..desktop.pages import Screen
from ..desktop.stats_watch import BACKSPACE, ENTER
from ..desktop.stats_tips import Tip, find_tip
from .picture import to_nsimage

log = logging.getLogger(__name__)

_KEYS = {"\x7f": BACKSPACE, "\x03": ENTER}  # as a Mac calls its delete key, and the Enter of the number pad


class StatsView(NSView):
    """Measures from the top left, like the picture does. scale is how many pixels there are to a point."""

    @objc.python_method
    def fill(self, screen: Screen, scale: float, on_click: Callable[[float, float], None],
             on_key: Callable[[str], bool]) -> None:
        """on_click is given the place in pixels, and on_key says whether it could use the key. Neither may raise."""
        self._scale, self._on_click, self._on_key = scale, on_click, on_key
        self._pointer: tuple[float, float] | None = None  # in pixels, while it is over the picture
        self._shown: Tip | None = None
        self.picture = NSImageView.alloc().init()
        self.addSubview_(self.picture)
        self.details = NSImageView.alloc().init()
        self.details.setHidden_(True)
        self.addSubview_(self.details)
        self.addTrackingArea_(NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), NSTrackingMouseMoved | NSTrackingMouseEnteredAndExited | NSTrackingActiveInKeyWindow
            | NSTrackingInVisibleRect, self, None))
        self.update(screen)

    @objc.python_method
    def update(self, screen: Screen) -> None:
        """Also renews the details of a bar that the pointer rests on."""
        size = _points(screen.picture, self._scale)
        self.picture.setImage_(to_nsimage(screen.picture, size))
        self.picture.setFrame_(((0, 0), size))
        self.picture.setAccessibilityLabel_(screen.text)
        self._tips = screen.tips
        self._point()

    def isFlipped(self) -> bool:
        return True

    def hitTest_(self, point):
        """The pictures would keep the clicks to themselves."""
        return self if objc.super(StatsView, self).hitTest_(point) else None

    def acceptsFirstResponder(self) -> bool:
        return True

    def keyDown_(self, event) -> None:
        key = event.charactersIgnoringModifiers()
        if not self._on_key(_KEYS.get(key, key)):
            objc.super(StatsView, self).keyDown_(event)

    def mouseDown_(self, event) -> None:
        self._on_click(*self._place(event))

    def mouseMoved_(self, event) -> None:
        self._pointer = self._place(event)
        self._point()

    @objc.python_method
    def _place(self, event) -> tuple[float, float]:
        point = self.convertPoint_fromView_(event.locationInWindow(), None)
        return point.x * self._scale, point.y * self._scale

    def mouseExited_(self, _event) -> None:
        self._pointer = None
        self._point()

    @objc.python_method
    def _point(self) -> None:
        self.show(find_tip(self._tips, *self._pointer) if self._pointer else None)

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


def _points(picture: Image.Image, scale: float) -> tuple[float, float]:
    return picture.width / scale, picture.height / scale
