"""Hands a picture to macOS."""
import io

from AppKit import NSData, NSImage
from PIL import Image


def to_nsimage(picture: Image.Image, points: tuple[float, float]) -> NSImage:
    data = io.BytesIO()
    picture.save(data, "PNG")
    image = NSImage.alloc().initWithData_(NSData.dataWithData_(data.getvalue()))
    image.setSize_(points)
    return image
