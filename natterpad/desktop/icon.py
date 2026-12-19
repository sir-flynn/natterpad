"""Draws the app's icons: the keypad's amber mic key, as in the README artwork."""
from PIL import Image, ImageDraw

TEAL = "#12343b"
AMBER = "#ffc145"
_SIZE = 256
_SCALE = 4  # drawn larger, then shrunk, for smooth edges


def draw_icon(tile: str, glyph: str, crossed: bool = False) -> Image.Image:
    """A key with a microphone on it, crossed out when something is wrong."""
    image = Image.new("RGBA", (_SIZE * _SCALE, _SIZE * _SCALE))
    draw = ImageDraw.Draw(image)
    _key(draw, (6, 6, 250, 250), 58, tile)
    _microphone(draw, glyph, 1.0)
    if crossed:
        _line(draw, (62, 194, 194, 62), 44, tile)
        _line(draw, (58, 198, 198, 58), 22, glyph)
    return image.resize((_SIZE, _SIZE), Image.Resampling.LANCZOS)


def draw_app_icon(size: int = _SIZE) -> Image.Image:
    """The same key set in a teal surround, for the program and its installer."""
    image = Image.new("RGBA", (_SIZE * _SCALE, _SIZE * _SCALE))
    draw = ImageDraw.Draw(image)
    _key(draw, (4, 4, 252, 252), 58, TEAL)
    _key(draw, (34, 34, 222, 222), 40, AMBER)
    _microphone(draw, TEAL, 0.8)
    return image.resize((size, size), Image.Resampling.LANCZOS)


def _key(draw: ImageDraw.ImageDraw, box: tuple[int, ...], radius: int, colour: str) -> None:
    draw.rounded_rectangle([side * _SCALE for side in box], radius=radius * _SCALE, fill=colour)


def _line(draw: ImageDraw.ImageDraw, ends: tuple[float, ...], width: float, colour: str) -> None:
    """A line with round ends."""
    points = [end * _SCALE for end in ends]
    draw.line(points, fill=colour, width=round(width * _SCALE))
    reach = width * _SCALE / 2
    for x, y in (points[:2], points[2:]):
        draw.ellipse((x - reach, y - reach, x + reach, y + reach), fill=colour)


def _microphone(draw: ImageDraw.ImageDraw, colour: str, size: float) -> None:
    def place(*values: float) -> list[float]:
        return [(128 + (value - 128) * size) for value in values]

    def scaled(*values: float) -> list[float]:
        return [value * _SCALE for value in place(*values)]

    width = 20 * size
    draw.rounded_rectangle(scaled(94, 40, 162, 150), radius=34 * size * _SCALE, fill=colour)
    draw.arc(scaled(62, 66, 194, 188), start=0, end=180, fill=colour, width=round(width * _SCALE))
    for x in (72, 184):
        _line(draw, tuple(place(x, 118, x, 127)), width, colour)
    _line(draw, tuple(place(128, 184, 128, 212)), width, colour)
