"""Shows the details of whatever the pointer is over in the stats window."""
import ctypes
import logging
from ctypes import wintypes

from ..desktop.stats_tips import Tip, find_tip
from .layer import paint_layer
from .winapi import (
    SW_HIDE, SW_SHOWNOACTIVATE, TME_LEAVE, TRACKMOUSEEVENT, WM_MOUSELEAVE, WM_MOUSEMOVE, WS_EX_LAYER, WS_POPUP,
    user32,
)

log = logging.getLogger(__name__)


class StatsHover:
    """The details have a window of their own, which closes together with the stats window that owns it."""

    def __init__(self, stats_window: int) -> None:
        self._stats_window = stats_window
        self._tips: list[Tip] = []
        self._pointer: tuple[int, int] | None = None  # while it is over the window
        self._shown: Tip | None = None
        self.handle = user32.CreateWindowExW(WS_EX_LAYER, "Static", None, WS_POPUP, 0, 0, 0, 0, stats_window,
                                             None, None, None)

    def change(self, tips: list[Tip]) -> None:
        """The figures are new, also those of a bar that the pointer rests on."""
        self._tips = tips
        self._point()

    def follow(self, message: wintypes.MSG) -> None:
        if message.message == WM_MOUSEMOVE:
            leaving = TRACKMOUSEEVENT(ctypes.sizeof(TRACKMOUSEEVENT), TME_LEAVE, self._stats_window, 0)
            user32.TrackMouseEvent(ctypes.byref(leaving))  # asks for WM_MOUSELEAVE
            self._pointer = message.lParam & 0xFFFF, message.lParam >> 16 & 0xFFFF
            self._point()
        elif message.message == WM_MOUSELEAVE:
            self._pointer = None
            self._point()

    def _point(self) -> None:
        self._show(find_tip(self._tips, *self._pointer) if self._pointer else None)

    def _show(self, tip: Tip | None) -> None:
        if tip is self._shown:
            return
        self._shown = tip
        if tip is None:
            user32.ShowWindow(self.handle, SW_HIDE)
            return
        corner = wintypes.POINT(*tip.corner)
        user32.ClientToScreen(self._stats_window, ctypes.byref(corner))
        try:
            paint_layer(self.handle, tip.picture, corner)
        except OSError as err:  # the stats themselves can still be read
            log.warning("the details could not be shown: %s", err)
            user32.ShowWindow(self.handle, SW_HIDE)  # it may hold the details of another bar, or old ones
            return
        user32.ShowWindow(self.handle, SW_SHOWNOACTIVATE)
