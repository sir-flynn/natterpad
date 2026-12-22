"""Hands a picture to Windows."""
import ctypes

from PIL import Image

from .winapi import BITMAPINFOHEADER, gdi32


def create_bitmap(size: tuple[int, int], pixels: bytes) -> int:
    """The pixels are four bytes each, blue first, from the top row down. The caller deletes the bitmap."""
    width, height = size
    header = BITMAPINFOHEADER(biSize=ctypes.sizeof(BITMAPINFOHEADER), biWidth=width, biHeight=-height,
                              biPlanes=1, biBitCount=32)  # a negative height puts the top row first
    memory = ctypes.c_void_p()
    bitmap = gdi32.CreateDIBSection(None, ctypes.byref(header), 0, ctypes.byref(memory), None, 0)
    if not bitmap:
        raise OSError("no bitmap")
    ctypes.memmove(memory, pixels, len(pixels))
    return bitmap


def solid_pixels(image: Image.Image) -> bytes:
    """For a picture without transparency."""
    return image.convert("RGB").tobytes("raw", "BGRX")
