"""Draws the app's icons with Pillow: the natterjack toad, in the colours of the README artwork."""
from collections.abc import Iterable

from PIL import Image, ImageDraw

from ..palette import POND
from .artwork import Curve, Point, Shape, small_toad, toad
from .look import Look

_SIZE = 256
_SMOOTH = 4  # drawn larger, then shrunk, for smooth edges
_GRID = 64  # the square that the shapes are drawn in
_SMALL = 32  # pixels, up to which the app icon shows the simpler toad
_BEND = 24  # straight pieces in each curve
_CLEAR = (0, 0, 0, 0)


def draw_icon(look: Look) -> Image.Image:
    """The toad near the clock: asleep, awake, calling, or with a warning."""
    return draw_shapes(small_toad(look), _SIZE)


def draw_app_icon(size: int = _SIZE, margin: float = 0) -> Image.Image:
    """The toad on a dark tile, for the program and its installer. margin is the part left clear at each side."""
    whole = size * _SMOOTH
    edge = whole * margin
    image = Image.new("RGBA", (whole, whole))
    tile = whole - 2 * edge
    ImageDraw.Draw(image).rounded_rectangle((edge, edge, whole - edge - 1, whole - edge - 1), tile * 0.23, fill=POND)
    shapes, part = (small_toad(Look.LISTENING), 0.8) if size <= _SMALL else (toad(), 0.78)
    picture = draw_shapes(shapes, round(tile * part), smooth=1)
    image.alpha_composite(picture, ((whole - picture.width) // 2, (whole - picture.height) // 2))
    return image.resize((size, size), Image.Resampling.LANCZOS)


def draw_shapes(shapes: Iterable[Shape], size: int, smooth: int = _SMOOTH) -> Image.Image:
    image = Image.new("RGBA", (size * smooth, size * smooth))
    draw = ImageDraw.Draw(image)
    for shape in shapes:
        _draw_shape(draw, shape, size * smooth / _GRID)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def _draw_shape(draw: ImageDraw.ImageDraw, shape: Shape, scale: float) -> None:
    if isinstance(shape, Curve):
        points = [(x * scale, y * scale) for x, y in _points(shape)]
        if shape.width:
            _draw_line(draw, points, shape.width * scale, shape.colour or _CLEAR)
        else:
            draw.polygon(points, fill=shape.colour or _CLEAR)
        return
    x, y, across, down = (value * scale for value in shape[:4])
    draw.ellipse((x - across, y - down, x + across, y + down), fill=shape.colour or _CLEAR)


def _draw_line(draw: ImageDraw.ImageDraw, points: list[Point], width: float, colour: str | tuple[int, ...]) -> None:
    """A line with round ends."""
    draw.line(points, fill=colour, width=round(width), joint="curve")
    reach = width / 2
    for x, y in (points[0], points[-1]):
        draw.ellipse((x - reach, y - reach, x + reach, y + reach), fill=colour)


def _points(curve: Curve) -> list[Point]:
    points = [curve.start]
    for step in curve.steps:
        if len(step) == 1:
            points.append(step[0])
            continue
        corners = (points[-1], *step)
        for part in range(1, _BEND + 1):
            t = part / _BEND
            weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
            points.append(tuple(sum(weight * corner[axis] for weight, corner in zip(weights, corners))
                                for axis in (0, 1)))
    return points
