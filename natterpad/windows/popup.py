"""The pop-up's window: always on top, see-through to clicks, and never focused."""
import ctypes
import logging
import math
import os
import threading
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageChops

from ..battery import Battery
from ..popup import View
from .motion import Motion
from .popup_image import draw_popup
from .winapi import (
    BITMAPINFOHEADER, BLENDFUNCTION, DPI_PER_MONITOR_AWARE_V2, MONITOR_DEFAULTTOPRIMARY, MONITORINFO, SW_HIDE,
    SW_SHOWNOACTIVATE, ULW_ALPHA, WM_APP, WM_TIMER, WS_EX_OVERLAY, WS_POPUP, gdi32, shcore, user32,
)

log = logging.getLogger(__name__)

_MARGIN, _RISE, _HOP = 56, 14, 36
_EXPIRE, _FRAME = 1, 2  # timers
_FRAME_MS = 16
_ARRIVE_SECONDS, _GLOW_SECONDS, _HOP_SECONDS = 0.16, 0.25, 1.1


class LayeredPopup:
    """Draws on its own thread. Only the newest view matters, so there is just one waiting."""

    def __init__(self) -> None:
        self.battery: Battery | None = None
        self._view: View | None = None
        self._drawn: View | None = None
        self._level = 0
        self._painted: tuple[View, int, Battery | None] | None = None
        self._moving = False
        self._arriving, self._glowing = Motion(_ARRIVE_SECONDS), Motion(_GLOW_SECONDS)
        self._hopping = Motion(_HOP_SECONDS)
        self._handle: int | None = None
        self._ready = threading.Event()
        threading.Thread(target=self._run, name="popup", daemon=True).start()

    def show(self, view: View) -> None:
        self._change(view)

    def hide(self) -> None:
        self._change(None)

    @property
    def handle(self) -> int | None:
        self._ready.wait()
        return self._handle

    def hear(self, level: int) -> None:
        if level != self._level:
            self._level = level
            self._wake()

    def _change(self, view: View | None) -> None:
        self._view = view
        self._wake()

    def _wake(self) -> None:
        if self.handle:
            user32.PostMessageW(self._handle, WM_APP, 0, 0)

    def _run(self) -> None:
        user32.SetThreadDpiAwarenessContext(DPI_PER_MONITOR_AWARE_V2)
        self._handle = user32.CreateWindowExW(WS_EX_OVERLAY, "Static", "Natterpad", WS_POPUP, 0, 0, 0, 0,
                                              None, None, None, None)
        self._ready.set()
        if not self._handle:
            log.error("the pop-up has no window (error %d)", ctypes.get_last_error())
            return
        message = wintypes.MSG()
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            try:
                self._act(message)
            except Exception as err:  # its words must not reach the log, so only the kind of error does
                log.error("the pop-up could not be drawn: %s", type(err).__name__)

    def _act(self, message: wintypes.MSG) -> None:
        if message.message == WM_TIMER and message.wParam == _EXPIRE:
            if self._view is self._drawn:  # otherwise a newer one is on its way
                self._view = None
        elif message.message not in (WM_APP, WM_TIMER):
            user32.DispatchMessageW(ctypes.byref(message))
            return
        user32.KillTimer(self._handle, _FRAME)
        view = self._view
        if view is None:
            user32.KillTimer(self._handle, _EXPIRE)
            user32.ShowWindow(self._handle, SW_HIDE)
            self._drawn = self._painted = None
            return
        if view is not self._drawn:
            self._begin(view)
        wanted = view, self._level, self.battery
        if wanted == self._painted and not self._moving:  # several messages may have been sent for one change
            return
        self._moving = min(self._arriving.progress, self._glowing.progress,
                           self._hopping.progress if view.hop else 1) < 1
        self._draw(*wanted)
        self._painted = wanted
        user32.ShowWindow(self._handle, SW_SHOWNOACTIVATE)
        if self._moving:
            user32.SetTimer(self._handle, _FRAME, _FRAME_MS, None)

    def _begin(self, view: View) -> None:
        """A view that has not been drawn before."""
        if self._drawn is None:
            self._arriving.start()
        if _corrected(view) > (_corrected(self._drawn) if self._drawn else 0):
            self._glowing.start()
        if view.hop:
            self._hopping.start()
        user32.KillTimer(self._handle, _EXPIRE)
        if view.seconds:
            user32.SetTimer(self._handle, _EXPIRE, int(view.seconds * 1000), None)
        self._drawn = view

    def _draw(self, view: View, level: int, battery: Battery | None) -> None:
        area, scale = _screen_in_use()
        font = Path(os.environ["SystemRoot"], "Fonts", "segoeui.ttf")
        image = draw_popup(view, battery, str(font), scale, level, self._glowing.progress)
        arrived = self._arriving.progress
        height = _leap(self._hopping.progress) if view.hop else 0.0
        corner = wintypes.POINT((area.left + area.right - image.width) // 2,
                                area.bottom - image.height - round((_MARGIN - _RISE * (1 - arrived) + height) * scale))
        _paint(self._handle, image, corner, arrived)


def _leap(progress: float) -> float:
    """Two hops, the second one smaller."""
    return _HOP * (1 - progress) * abs(math.sin(2 * math.pi * progress))


def _corrected(view: View) -> int:
    """How many phrases have corrections."""
    return sum(any(piece.corrected for piece in card) for card in view.cards)


def _screen_in_use() -> tuple[wintypes.RECT, float]:
    """The part of the screen that the taskbar leaves free, where the focused window is, and its scaling."""
    monitor = user32.MonitorFromWindow(user32.GetForegroundWindow(), MONITOR_DEFAULTTOPRIMARY)
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    dpi = wintypes.UINT(96)
    shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi), ctypes.byref(wintypes.UINT()))
    return info.rcWork, dpi.value / 96


def _paint(window: int, image: Image.Image, corner: wintypes.POINT, opacity: float) -> None:
    header = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=image.width,
                              biHeight=-image.height, biPlanes=1, biBitCount=32)  # negative: top row first
    pixels = ctypes.c_void_p()
    context = gdi32.CreateCompatibleDC(None)
    bitmap = gdi32.CreateDIBSection(context, ctypes.byref(header), 0, ctypes.byref(pixels), None, 0)
    if not bitmap:
        gdi32.DeleteDC(context)
        raise OSError("no bitmap")
    data = _premultiplied(image)
    ctypes.memmove(pixels, data, len(data))
    old = gdi32.SelectObject(context, bitmap)
    blend = BLENDFUNCTION(SourceConstantAlpha=round(255 * opacity), AlphaFormat=1)
    done = user32.UpdateLayeredWindow(window, None, ctypes.byref(corner),
                                      ctypes.byref(wintypes.SIZE(image.width, image.height)), context,
                                      ctypes.byref(wintypes.POINT()), 0, ctypes.byref(blend), ULW_ALPHA)
    gdi32.SelectObject(context, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(context)
    if not done:
        raise OSError("not drawn")


def _premultiplied(image: Image.Image) -> bytes:
    """Windows wants each colour already faded by the transparency, in blue, green, red order."""
    red, green, blue, alpha = image.split()
    faded = [ImageChops.multiply(channel, alpha) for channel in (blue, green, red)]
    return Image.merge("RGBA", (*faded, alpha)).tobytes()
