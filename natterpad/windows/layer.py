"""Puts a see-through picture on the screen, in a window that has no other content."""
import ctypes
from ctypes import wintypes

from PIL import Image, ImageChops

from .bitmap import create_bitmap
from .winapi import BLENDFUNCTION, ULW_ALPHA, gdi32, user32


def paint_layer(window: int, image: Image.Image, corner: wintypes.POINT, opacity: float = 1) -> None:
    bitmap = create_bitmap(image.size, _premultiplied(image))
    context = gdi32.CreateCompatibleDC(None)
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
