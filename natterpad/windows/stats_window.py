"""The stats and the settings, in a window."""
import ctypes
import logging
import os
import sys
import threading
from collections.abc import Callable
from ctypes import wintypes
from functools import lru_cache
from pathlib import Path

from ..desktop.canvas import Fonts
from ..desktop.clicks import HEIGHT, WIDTH, Page
from ..desktop.stats_watch import BACKSPACE, CHECK_SECONDS, ENTER, ESCAPE, StatsWatch
from .screen import screen_in_use
from .stats_view import StatsView
from .winapi import (
    DPI_PER_MONITOR_AWARE_V2, DWMWA_USE_IMMERSIVE_DARK_MODE, IDC_ARROW, SW_SHOWNORMAL, VK_0, VK_BACK, VK_ESCAPE,
    VK_NUMPAD0, VK_RETURN, WM_CLOSE, WM_KEYDOWN, WM_LBUTTONDOWN, WM_TIMER, WNDCLASSW, WS_FIXED_WINDOW, dwmapi,
    kernel32, shell32, user32,
)

log = logging.getLogger(__name__)

_CLASS = "NatterpadStats"
_KEYS = {VK_BACK: BACKSPACE, VK_RETURN: ENTER, VK_ESCAPE: ESCAPE,
         **{first + digit: str(digit) for first in (VK_0, VK_NUMPAD0) for digit in range(10)}}
_CHECK = 1  # the number of the timer
_TITLE_BAR = 40  # points, more than Windows needs, so that the whole window fits on a small screen


class StatsWindow:
    """One window at a time, each on its own thread. It follows the figures while it is open."""

    def __init__(self, open_file: Callable[[str], None]) -> None:
        self._open_file = open_file
        self.handle: int | None = None
        self._opening = threading.Lock()

    def open(self, page: Page = Page.STATS) -> None:
        threading.Thread(target=self._run, args=(page,), name="stats", daemon=True).start()

    def close(self) -> None:
        user32.PostMessageW(self.handle, WM_CLOSE, 0, 0)

    def _run(self, page: Page) -> None:
        user32.SetThreadDpiAwarenessContext(DPI_PER_MONITOR_AWARE_V2)
        view = handle = None
        try:
            with self._opening:
                if self.handle:
                    self.close()
                area, scale = screen_in_use()
                room = min((area.right - area.left) / WIDTH, (area.bottom - area.top) / (HEIGHT + _TITLE_BAR))
                watch = StatsWatch(_fonts(), min(scale, room), page, self._open_file)
                screen = watch.draw()
                handle = self.handle = _create(area, screen.picture.size)
                view = StatsView(handle, screen.picture.size)
                view.show(screen)
                user32.ShowWindow(handle, SW_SHOWNORMAL)
                user32.SetForegroundWindow(handle)
            _wait(handle, view, watch)
        except Exception:
            log.exception("the stats could not be shown")
        finally:
            if view:
                view.free()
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


def _create(area: wintypes.RECT, size: tuple[int, int]) -> int:
    """A window, still hidden, just large enough for the picture, in the middle of the screen."""
    handle = user32.CreateWindowExW(0, _window_class(), "Natterpad", WS_FIXED_WINDOW, area.left, area.top,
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
    return handle


def _wait(handle: int, view: StatsView, watch: StatsWatch) -> None:
    """Until the window is closed, which also ends its timer."""
    user32.SetTimer(handle, _CHECK, int(CHECK_SECONDS * 1000), None)
    message = wintypes.MSG()
    while user32.IsWindow(handle) and user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
        if message.message == WM_KEYDOWN and message.wParam in _KEYS:
            if watch.key(_KEYS[message.wParam]):
                _refresh(view, watch)
            elif message.wParam == VK_ESCAPE:
                user32.DestroyWindow(handle)
        elif message.message == WM_TIMER:
            _refresh(view, watch)
        elif message.message == WM_LBUTTONDOWN:
            watch.click(message.lParam & 0xFFFF, message.lParam >> 16 & 0xFFFF)
            _refresh(view, watch)  # begins at once to draw what has changed
        else:
            view.hover.follow(message)
            user32.TranslateMessage(ctypes.byref(message))
            user32.DispatchMessageW(ctypes.byref(message))


def _refresh(view: StatsView, watch: StatsWatch) -> None:
    screen = watch.newer()
    if not screen:
        return
    try:
        view.show(screen)
    except OSError as err:  # the last figures can still be read
        log.warning("the new stats could not be shown: %s", type(err).__name__)
