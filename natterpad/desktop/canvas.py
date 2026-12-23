"""A picture to draw text and bars on, measured in points so that it is sharp at any scaling."""
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont

_SMOOTH = 4  # corners are drawn larger, then shrunk
_MARGIN = 0.97  # as the widths of letters don't shrink evenly


class Fonts(NamedTuple):
    """Two weights, each a font file and which of the fonts inside it."""
    regular: tuple[str, int]
    bold: tuple[str, int]


class Canvas:
    def __init__(self, width: float, height: float, colour: str | None, fonts: Fonts, scale: float) -> None:
        """Without a colour, what is not drawn on stays clear."""
        self._fonts, self._scale = fonts, scale
        self._sizes: dict[tuple[float, bool], ImageFont.FreeTypeFont] = {}
        self.image = Image.new("RGB" if colour else "RGBA", (self.px(width), self.px(height)), colour or 0)
        self._draw = ImageDraw.Draw(self.image)

    def px(self, points: float) -> int:
        return round(points * self._scale)

    def text(self, x: float, middle: float, text: str, size: float, colour: str, bold: bool = False,
             align: str = "l") -> None:
        """align says which part of the text is at x: l for left, m for middle and r for right."""
        self._draw.text((self.px(x), self.px(middle)), text, fill=colour, font=self._font(size, bold),
                        anchor=f"{align}m")

    def fit(self, text: str, width: float, size: float, bold: bool = False) -> float:
        """The size, or a smaller one with which the whole text is no wider than this."""
        wide = self._font(size, bold).getlength(text) / self._scale
        return size if wide <= width else size * width / wide * _MARGIN

    def box(self, left: float, top: float, right: float, bottom: float, colour: str, radius: float,
            square_side: str = "") -> None:
        """A rounded box. The corners at its square side, "left" or "bottom", are left sharp."""
        edges = [self.px(edge) for edge in (left, top, right, bottom)]
        width, height = max(1, edges[2] - edges[0]), max(1, edges[3] - edges[1])
        mask = Image.new("L", (width * _SMOOTH, height * _SMOOTH))
        corners = (square_side != "left", True, square_side != "bottom", not square_side)  # clockwise from top left
        radius = min(self.px(radius), width, height) if square_side else min(self.px(radius), width // 2, height // 2)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius * _SMOOTH, fill=255,
                                               corners=corners)
        self.image.paste(colour, (edges[0], edges[1]), mask.resize((width, height), Image.Resampling.LANCZOS))

    def line(self, left: float, right: float, y: float, colour: str) -> None:
        self._draw.line((self.px(left), self.px(y), self.px(right), self.px(y)), fill=colour, width=max(1, self.px(1)))

    def picture(self, x: float, y: float, picture: Image.Image) -> None:
        self.image.paste(picture, (self.px(x), self.px(y)), picture)

    def _font(self, size: float, bold: bool) -> ImageFont.FreeTypeFont:
        if (size, bold) not in self._sizes:
            path, index = self._fonts.bold if bold else self._fonts.regular
            self._sizes[size, bold] = ImageFont.truetype(path, self.px(size), index=index)
        return self._sizes[size, bold]
