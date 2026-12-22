"""Which screen is in use, and how large things are on it."""
import ctypes
from ctypes import wintypes

from .winapi import MONITOR_DEFAULTTOPRIMARY, MONITORINFO, shcore, user32


def screen_in_use() -> tuple[wintypes.RECT, float]:
    """The part of the screen that the taskbar leaves free, where the focused window is, and its scaling."""
    monitor = user32.MonitorFromWindow(user32.GetForegroundWindow(), MONITOR_DEFAULTTOPRIMARY)
    info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())
    dpi = wintypes.UINT(96)
    shcore.GetDpiForMonitor(monitor, 0, ctypes.byref(dpi), ctypes.byref(wintypes.UINT()))
    return info.rcWork, dpi.value / 96
