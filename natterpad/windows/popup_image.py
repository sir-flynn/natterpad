"""Draws the pop-up as a picture, in the colours of the README's artwork."""
from functools import lru_cache

from PIL import Image, ImageColor, ImageDraw, ImageFont

from ..battery import Battery
from ..palette import POND, QUIET, STRIPE, THROAT, TOAD
from ..popup import Card, Piece, View
from .throat import ACROSS, draw_throat

_WIDTH, _PADDING, _TEXT_LEFT, _FONT, _LINE, _RADIUS = 656, 18, 82, 19, 27, 26  # at 100% scaling
_BULGE, _INSET = 8, 4  # how far the throat stands out, to the left and above and below
_BORDER, _BETWEEN = 2, 4
_SEE_THROUGH = "cc"  # 80% solid

Colour = str | tuple[int, ...]


def draw_popup(view: View, battery: Battery | None, font_path: str, scale: float, level: int = 0,
               glow: float = 1.0) -> Image.Image:
    """Every phrase on its own panel, the newest at the top and the battery on the oldest.

    The level is how loud the voice is, and the glow how far the marks on the last
    corrected phrase have come up.
    """
    font = _font(font_path, round(_FONT * scale))
    newest = len(view.cards) - 1
    glowing = max((index for index, card in enumerate(view.cards) if any(piece.corrected for piece in card)), default=0)
    panels = [_draw_card(card, None if index else battery, index == newest, view.listening, font, font_path, scale,
                         level, glow if index == glowing else 1.0)
              for index, card in reversed(list(enumerate(view.cards)))]
    gap = round(_BETWEEN * scale)
    image = Image.new("RGBA", (panels[0].width, sum(panel.height + gap for panel in panels) - gap))
    top = 0
    for panel in panels:
        image.paste(panel, (0, top))
        top += panel.height + gap
    return image


@lru_cache(maxsize=4)
def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def _draw_card(card: Card, battery: Battery | None, newest: bool, listening: bool, font: ImageFont.FreeTypeFont,
               font_path: str, scale: float, level: int, glow: float) -> Image.Image:
    def px(size: float) -> int:
        return round(size * scale)

    fill, edge = (TOAD, POND) if listening and not newest else (POND, TOAD)
    lines = _wrap(card, font, px(_WIDTH - _TEXT_LEFT - _PADDING))
    text_height = len(lines) * _LINE
    height = max(ACROSS, text_height + 2 * _PADDING)
    image = Image.new("RGBA", (px(_WIDTH), px(height)))
    corner = px(_BULGE), px(_INSET)
    panel = _draw_panel((image.width - corner[0], image.height - 2 * corner[1]), px(_RADIUS), px(_BORDER),
                        fill if listening else fill + _SEE_THROUGH, edge)
    image.alpha_composite(panel, corner)
    hearing = listening and newest
    image.alpha_composite(draw_throat(battery, STRIPE if hearing else edge, image.height, scale,
                                      font_path, level if hearing else 0))
    draw = ImageDraw.Draw(image)
    top = (height - text_height) / 2
    for number, line in enumerate(lines):
        x, middle = float(px(_TEXT_LEFT)), px(top + (number + 0.5) * _LINE)
        for text, corrected, shown in line:
            end = x + font.getlength(text)
            if corrected and shown:
                draw.rectangle((x, middle - px(_LINE / 2 - 1), end, middle + px(_LINE / 2 - 2)),
                               fill=_mix(STRIPE, fill, shown * glow))
            colour = _mix(POND, THROAT, glow) if corrected else ImageColor.getrgb(THROAT if card else QUIET)
            if shown:
                draw.text((x, middle), text, font=font, fill=_mix(colour, fill, shown), anchor="lm")
            x = end
    return image


def _mix(colour: Colour, behind: Colour, amount: float) -> tuple[int, ...]:
    """This much of the first colour over the second."""
    over, under = (ImageColor.getrgb(side) if isinstance(side, str) else side for side in (colour, behind))
    return tuple(round(a * amount + b * (1 - amount)) for a, b in zip(over, under))


def _wrap(card: Card, font: ImageFont.FreeTypeFont, width: int) -> list[list[Piece]]:
    """Break the text into lines at spaces. Each line is a list of pieces."""
    lines: list[list[Piece]] = [[]]
    used = 0.0
    for text, corrected, shown in card or (Piece("Listening…"),):
        for piece in text.replace(" ", "\0 \0").split("\0"):
            size = font.getlength(piece)
            if used + size > width and lines[-1]:
                lines.append([])
                used = 0.0
            if piece and (piece != " " or lines[-1]):
                lines[-1].append(Piece(piece, corrected, shown))
                used += size
    return lines


@lru_cache(maxsize=32)  # it is drawn again for every frame
def _draw_panel(size: tuple[int, int], radius: int, border: int, fill: str, edge: str) -> Image.Image:
    smooth = 4
    panel = Image.new("RGBA", (size[0] * smooth, size[1] * smooth))
    ImageDraw.Draw(panel).rounded_rectangle((0, 0, panel.width - 1, panel.height - 1), radius * smooth, fill=fill,
                                            outline=edge, width=border * smooth)
    return panel.resize(size, Image.Resampling.LANCZOS)
