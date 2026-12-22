"""Curves with smooth edges on a part of a canvas. They are drawn larger, then shrunk."""
import math
from collections.abc import Sequence

from PIL import Image, ImageColor, ImageDraw

from .canvas import Canvas
from .clicks import Area

Point = tuple[float, float]

_LARGER = 3
_PIECES = 16  # straight ones between two points of a curve


class Smooth:
    """Everything is in the points of the canvas. finish() puts it there."""

    def __init__(self, canvas: Canvas, area: Area) -> None:
        self._canvas, self._area = canvas, area
        left, top, right, bottom = map(canvas.px, area)
        self._size = right - left, bottom - top
        self._image = Image.new("RGBA", tuple(side * _LARGER for side in self._size))
        self._each = self._image.width / (area[2] - area[0])

    def _at(self, point: Point) -> Point:
        return (point[0] - self._area[0]) * self._each, (point[1] - self._area[1]) * self._each

    def fill(self, points: Sequence[Point], colour: str, solid: float) -> None:
        layer = Image.new("RGBA", self._image.size)
        ImageDraw.Draw(layer).polygon(list(map(self._at, points)),
                                      fill=(*ImageColor.getrgb(colour), round(255 * solid)))
        self._image.alpha_composite(layer)

    def line(self, points: Sequence[Point], colour: str, width: float) -> None:
        places, thick = list(map(self._at, points)), width * self._each
        draw = ImageDraw.Draw(self._image)
        draw.line(places, fill=colour, width=round(thick), joint="curve")
        for x, y in (places[0], places[-1]):
            draw.ellipse((x - thick / 2, y - thick / 2, x + thick / 2, y + thick / 2), fill=colour)

    def dashes(self, points: Sequence[Point], colour: str, width: float) -> None:
        """Every second piece of a line."""
        for start in range(0, len(points) - 1, 2):
            self.line(points[start:start + 2], colour, width)

    def dot(self, point: Point, radius: float, colour: str, edge: str) -> None:
        x, y = self._at(point)
        for reach, paint in ((radius + 2, edge), (radius, colour)):
            far = reach * self._each
            ImageDraw.Draw(self._image).ellipse((x - far, y - far, x + far, y + far), fill=paint)

    def finish(self) -> None:
        self._canvas.picture(*self._area[:2], self._image.resize(self._size, Image.Resampling.LANCZOS))


def curve(points: Sequence[Point]) -> list[Point]:
    """Through every point, without going higher or lower than the two beside it."""
    bent = []
    for (left, first), (right, last) in zip(points, points[1:]):
        for piece in range(_PIECES):
            part = piece / _PIECES
            bent.append((left + (right - left) * part, first + (last - first) * ease(part)))
    return [*bent, points[-1]]


def ease(part: float) -> float:
    return (1 - math.cos(math.pi * part)) / 2
