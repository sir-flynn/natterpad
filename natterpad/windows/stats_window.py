"""The stats, in a window of their own."""
import ctypes
import logging
import os
import sys
import threading
from ctypes import wintypes
from functools import lru_cache
from pathlib import Path

from ..desktop.canvas import Fonts
from ..desktop.stats_image import HEIGHT, WIDTH
from ..desktop.stats_screen import draw_saved
from .bitmap import create_bitmap, solid_pixels
from .screen import screen_in_use
from .stats_hover import StatsHover
from .winapi import (
    DPI_PER_MONITOR_AWARE_V2, DWMWA_USE_IMMERSIVE_DARK_MODE, IDC_ARROW, IMAGE_BITMAP, SS_BITMAP, STM_SETIMAGE,
    SW_SHOWNORMAL, VK_ESCAPE, WM_CLOSE, WM_KEYDOWN, WNDCLASSW, WS_CHILD, WS_FIXED_WINDOW, WS_VISIBLE, dwmapi, gdi32,
    kernel32, shell32, user32,
)

log = logging.getLogger(__name__)

_CLASS = "NatterpadStats"
_TITLE_BAR = 40  # points, more than Windows needs, so that the whole window fits on a small screen


class StatsWindow:
    """One window at a time, each on its own thread. Opening it again shows the newest figures."""

    def __init__(self) -> None:
        self.handle: int | None = None
        self._opening = threading.Lock()

    def open(self) -> None:
        threading.Thread(target=self._run, name="stats", daemon=True).start()

    def close(self) -> None:
        user32.PostMessageW(self.handle, WM_CLOSE, 0, 0)

    def _run(self) -> None:
        user32.SetThreadDpiAwarenessContext(DPI_PER_MONITOR_AWARE_V2)
        bitmap = None
        try:
            with self._opening:
                if self.handle:
                    self.close()
                area, scale = screen_in_use()
                room = min((area.right - area.left) / WIDTH, (area.bottom - area.top) / (HEIGHT + _TITLE_BAR))
                screen = draw_saved(_fonts(), min(scale, room))
                bitmap = create_bitmap(screen.picture.size, solid_pixels(screen.picture))
                handle = self.handle = _create(area, screen.picture.size, bitmap, screen.text)
            _wait(handle, StatsHover(handle, screen.tips))
        except Exception:
            log.exception("the stats could not be shown")
            return
        finally:
            gdi32.DeleteObject(bitmap)
        with self._opening:
            if self.handle == handle:
                self.handle = None


def _fonts() -> Fonts:
    folder = Path(os.environ["SystemRoot"], "Fonts")
    return Fonts((str(folder / "segoeui.ttf"), 0), (str(folder / "segoeuib.ttf"), 0))


@lru_cache(maxsize=1)
def _window_class() -> str:
    kind = WNDCLASSW(lpfnWndProc=ctypes.cast(user32.DefWindowProcW, ctypes.c_void_p), lpszClassName=_CLASS,
                     hInstance=kernel32.GetModuleHandleW(None), hCursor=user32.LoadCursorW(None, IDC_ARROW),
                     hIcon=shell32.ExtractIconW(None, sys.executable, 0))
    if not user32.RegisterClassW(ctypes.byref(kind)):
        raise ctypes.WinError(ctypes.get_last_error())
    return _CLASS


def _create(area: wintypes.RECT, size: tuple[int, int], bitmap: int, text: str) -> int:
    """A window just large enough for the picture, in the middle of the screen."""
    handle = user32.CreateWindowExW(0, _window_class(), "Natterpad stats", WS_FIXED_WINDOW, area.left, area.top,
                                    *size, None, None, None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    dark = wintypes.BOOL(True)  # an older Windows 10 ignores it
    dwmapi.DwmSetWindowAttribute(handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark))
    outer, inner = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(handle, ctypes.byref(outer))
    user32.GetClientRect(handle, ctypes.byref(inner))
    width = size[0] + outer.right - outer.left - inner.right
    height = size[1] + outer.bottom - outer.top - inner.bottom
    user32.MoveWindow(handle, max(area.left, (area.left + area.right - width) // 2),
                      max(area.top, (area.top + area.bottom - height) // 2), width, height, False)
    picture = user32.CreateWindowExW(0, "Static", None, WS_CHILD | WS_VISIBLE | SS_BITMAP, 0, 0, *size,
                                     handle, None, None, None)
    user32.SendMessageW(picture, STM_SETIMAGE, IMAGE_BITMAP, bitmap)
    user32.SetWindowTextW(picture, text)
    user32.ShowWindow(handle, SW_SHOWNORMAL)
    user32.SetForegroundWindow(handle)
    return handle


def _wait(handle: int, hover: StatsHover) -> None:
    """Until the window is closed."""
    message = wintypes.MSG()
    while user32.IsWindow(handle) and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == WM_KEYDOWN and message.wParam == VK_ESCAPE:
            user32.DestroyWindow(handle)
        else:
            hover.follow(message)
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))
