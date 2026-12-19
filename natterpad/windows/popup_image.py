"""Draws the pop-up as a picture, in the colours of the README's artwork."""
from PIL import Image, ImageDraw, ImageFont

from ..battery import Battery
from ..palette import POND, QUIET, STRIPE, THROAT, TOAD
from ..popup import Card, View
from .throat import PUFFED, RESTING, draw_throat

_WIDTH, _PADDING, _TEXT_LEFT, _FONT, _LINE, _RADIUS = 680, 18, 110, 19, 27, 26  # at 100% scaling
_BULGE, _INSET = 8, 4  # how far the throat stands out, to the left and above and below
_BORDER, _BETWEEN = 2, 4


def draw_popup(view: View, battery: Battery | None, font_path: str, scale: float) -> Image.Image:
    """Every phrase on its own panel, the newest at the top and the battery on the oldest."""
    font = ImageFont.truetype(font_path, round(_FONT * scale))
    newest = len(view.cards) - 1  # the only one that can still be heard
    panels = [_draw_card(card, None if index else battery, index == newest, index == newest and not view.seconds,
                         font, scale)
              for index, card in reversed(list(enumerate(view.cards)))]
    gap = round(_BETWEEN * scale)
    image = Image.new("RGBA", (panels[0].width, sum(panel.height + gap for panel in panels) - gap))
    top = 0
    for panel in panels:
        image.paste(panel, (0, top))
        top += panel.height + gap
    return image


def _draw_card(card: Card, battery: Battery | None, newest: bool, heard: bool, font: ImageFont.FreeTypeFont,
               scale: float) -> Image.Image:
    def px(size: float) -> int:
        return round(size * scale)

    fill, edge = (POND, TOAD) if newest else (TOAD, POND)
    lines = _wrap(card, font, px(_WIDTH - _TEXT_LEFT - _PADDING))
    text_height = len(lines) * _LINE
    across = PUFFED if heard else RESTING
    height = max(across, text_height + 2 * _PADDING)
    image = Image.new("RGBA", (px(_WIDTH), px(height)))
    throat_left = (PUFFED - across) // 2
    _draw_panel(image, (px(throat_left + _BULGE), px(_INSET)), px(_RADIUS), px(_BORDER), fill, edge)
    throat = draw_throat(heard, battery, edge, scale)
    image.alpha_composite(throat, (px(throat_left), (image.height - throat.height) // 2))
    draw = ImageDraw.Draw(image)
    top = (height - text_height) / 2
    for number, line in enumerate(lines):
        x, middle = float(px(_TEXT_LEFT)), px(top + (number + 0.5) * _LINE)
        for text, corrected in line:
            end = x + font.getlength(text)
            if corrected:
                draw.rectangle((x, middle - px(_LINE / 2 - 1), end, middle + px(_LINE / 2 - 2)), fill=STRIPE)
            colour = POND if corrected else THROAT if card else QUIET
            draw.text((x, middle), text, font=font, fill=colour, anchor="lm")
            x = end
    return image


def _wrap(card: Card, font: ImageFont.FreeTypeFont, width: int) -> list[list[tuple[str, bool]]]:
    """Break the text into lines at spaces. Each line is a list of pieces."""
    lines: list[list[tuple[str, bool]]] = [[]]
    used = 0.0
    for text, corrected in card or (("Listening…", False),):
        for piece in text.replace(" ", "\0 \0").split("\0"):
            size = font.getlength(piece)
            if used + size > width and lines[-1]:
                lines.append([])
                used = 0.0
            if piece and (piece != " " or lines[-1]):
                lines[-1].append((piece, corrected))
                used += size
    return lines


def _draw_panel(image: Image.Image, corner: tuple[int, int], radius: int, border: int, fill: str, edge: str) -> None:
    """Fill the picture from this corner to the right, leaving the same space below as above."""
    smooth = 4
    size = (image.width - corner[0], image.height - 2 * corner[1])
    panel = Image.new("RGBA", (size[0] * smooth, size[1] * smooth))
    ImageDraw.Draw(panel).rounded_rectangle((0, 0, panel.width - 1, panel.height - 1), radius * smooth, fill=fill,
                                            outline=edge, width=border * smooth)
    image.alpha_composite(panel.resize(size, Image.Resampling.LANCZOS), corner)
