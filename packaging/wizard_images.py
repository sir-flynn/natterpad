"""Draws the pictures of the Windows installer: a toad calling on top of the keypad, whose mic key is held."""
from pathlib import Path
from typing import NamedTuple

from PIL import Image, ImageDraw

from natterpad.desktop.artwork import MICROPHONE, toad
from natterpad.desktop.icon import draw_app_icon, draw_shapes
from natterpad.palette import LEAF, POND, STRIPE

# What Inno Setup shows at 100, 125, 150, 200 and 250% scaling, so that it never has to stretch one.
_SIDES = ((202, 386), (269, 515), (336, 643), (430, 824), (534, 1022))
_CORNERS = (58, 77, 97, 124, 159)
_SMOOTH = 4  # drawn larger, then shrunk, for smooth edges

_TOAD = (36, 24, 130)  # left, top and size, in a picture 202 wide
_PAD = (51, 150, 100)  # left, top and width
_VOICE = (7, 15, 26, 12, 20, 9)  # the height of each stroke


class Theme(NamedTuple):
    panel: str
    body: str
    edge: str
    cap: str
    skin: str


THEMES = {"light": Theme("#d7e0b0", "#9ba57a", "#6f7a4e", "#fbf9ee", "#6f8a2a"),
          "dark": Theme(POND, "#8f9870", "#5e6743", "#f4f1e0", LEAF)}


def draw_side(theme: Theme, size: tuple[int, int]) -> Image.Image:
    """The picture beside the first and last pages. The voice runs off its right edge, towards the words."""
    scale = size[0] / _SIDES[0][0] * _SMOOTH
    image = Image.new("RGB", (size[0] * _SMOOTH, size[1] * _SMOOTH), theme.panel)
    draw = ImageDraw.Draw(image)

    def box(x: float, y: float, width: float, height: float, radius: float, colour: str) -> None:
        corners = [round(value * scale) for value in (x, y, x + width, y + height)]
        draw.rounded_rectangle(corners, radius * scale, fill=colour)

    left, top, width = _PAD
    unit = width / 124  # the keypad is 124 wide in the README's pictures too
    key = top + 172 * unit
    middle = key + 44 * unit
    box(left + width - 20, middle - 22, 202, 44, 0, STRIPE)
    for number, height in enumerate(_VOICE):
        box(left + width + 5 + number * 7.4, middle - height / 2, 4, height, 2, POND)
    box(left, top, width, 460 * unit, 22 * unit, theme.body)
    for slot in range(5):
        box(left + (30 + slot * 14) * unit, top + 18 * unit, 8 * unit, 22 * unit, 4 * unit, theme.edge)
    for down, radius, colour in ((104, 50, theme.edge), (100, 48, theme.cap)):
        box(left + (62 - radius) * unit, top + (down - radius) * unit, 2 * radius * unit, 2 * radius * unit,
            radius * unit, colour)
    box(left + 59 * unit, top + 60 * unit, 6 * unit, 20 * unit, 3 * unit, POND)
    box(left + 16 * unit, top + 168 * unit, 92 * unit, 276 * unit, 14 * unit, theme.edge)
    for number, colour in enumerate((STRIPE, theme.cap, theme.cap)):
        box(left + 20 * unit, key + number * 90 * unit, 84 * unit, 88 * unit, 12 * unit, colour)
    _place(image, MICROPHONE, left + 38 * unit, middle - 24 * unit, 48 * unit, scale)
    _place(image, toad(theme.skin), *_TOAD, scale)
    return image.resize(size, Image.Resampling.LANCZOS)


def _place(image: Image.Image, shapes: tuple, x: float, y: float, size: float, scale: float) -> None:
    picture = draw_shapes(shapes, round(size * scale), smooth=1)
    image.paste(picture, (round(x * scale), round(y * scale)), picture)


def save_all(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, theme in THEMES.items():
        for size in _SIDES:
            draw_side(theme, size).save(folder / f"side-{name}-{size[0]}.png")
    for size in _CORNERS:
        draw_app_icon(size, margin=0.1).save(folder / f"corner-{size}.png")
