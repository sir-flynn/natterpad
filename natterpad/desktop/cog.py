"""The sign for settings."""
from math import cos, pi, sin

from PIL import Image, ImageDraw

_TEETH = 8
_SMOOTH = 8  # drawn larger, then shrunk
# Around one tooth: how far along it, from 0 to 1, and how far out, as a part of the radius.
_TOOTH = ((0.0, 0.72), (0.22, 0.72), (0.32, 1.0), (0.68, 1.0), (0.78, 0.72))
_HOLE = 0.32


def draw_cog(size: int, colour: str) -> Image.Image:
    middle = size * _SMOOTH / 2
    mask = Image.new("L", (size * _SMOOTH, size * _SMOOTH))
    draw = ImageDraw.Draw(mask)
    points = []
    for tooth in range(_TEETH):
        for along, out in _TOOTH:
            angle = 2 * pi * (tooth + along) / _TEETH
            points.append((middle + middle * out * cos(angle), middle + middle * out * sin(angle)))
    draw.polygon(points, fill=255)
    hole = middle * _HOLE
    draw.ellipse((middle - hole, middle - hole, middle + hole, middle + hole), fill=0)
    picture = Image.new("RGBA", (size, size), colour)
    picture.putalpha(mask.resize((size, size), Image.Resampling.LANCZOS))
    return picture
