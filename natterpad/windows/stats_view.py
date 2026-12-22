"""What is in the stats window: the picture, its text for screen readers, and the details of a bar."""
import ctypes

from ..desktop.stats_screen import StatsScreen
from .bitmap import create_bitmap, solid_pixels
from .stats_hover import StatsHover
from .winapi import IMAGE_BITMAP, SS_BITMAP, STM_SETIMAGE, WS_CHILD, WS_VISIBLE, gdi32, user32


class StatsView:
    """Used only by the thread that the window belongs to."""

    def __init__(self, window: int, size: tuple[int, int]) -> None:
        self._bitmap: int | None = None
        self._picture = user32.CreateWindowExW(0, "Static", None, WS_CHILD | WS_VISIBLE | SS_BITMAP, 0, 0, *size,
                                               window, None, None, None)
        if not self._picture:
            raise ctypes.WinError(ctypes.get_last_error())
        self.hover = StatsHover(window)

    def show(self, screen: StatsScreen) -> None:
        """Every picture has the same size. If this one can't be shown, the last one stays."""
        old, self._bitmap = self._bitmap, create_bitmap(screen.picture.size, solid_pixels(screen.picture))
        shown = user32.SendMessageW(self._picture, STM_SETIMAGE, IMAGE_BITMAP, self._bitmap)
        for bitmap in {old, shown} - {None, 0}:  # Windows leaves that to us, also for a copy that it made itself
            gdi32.DeleteObject(bitmap)
        user32.SetWindowTextW(self._picture, screen.text)
        self.hover.change(screen.tips)

    def free(self) -> None:
        gdi32.DeleteObject(self._bitmap)
