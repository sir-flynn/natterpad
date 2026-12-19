"""Draws the pop-up as a picture, in the colours of the README's artwork."""
from PIL import Image, ImageDraw, ImageFont

from ..desktop.icon import AMBER, TEAL, draw_icon
from ..popup import View

_WHITE, _QUIET = "#edf5f7", "#8ba3a7"
_WIDTH, _PADDING, _KEY, _GAP, _FONT, _LINE, _RADIUS = 680, 16, 40, 16, 19, 27, 16  # at 100% scaling


def draw_popup(view: View, font_path: str, scale: float) -> Image.Image:
    def px(size: float) -> int:
        return round(size * scale)

    font = ImageFont.truetype(font_path, px(_FONT))
    left = _PADDING + _KEY + _GAP
    lines = _wrap(view, font, px(_WIDTH - left - _PADDING))
    text_height = len(lines) * _LINE
    height = max(_KEY, text_height) + 2 * _PADDING
    image = _panel(px(_WIDTH), px(height), px(_RADIUS))
    key = draw_icon(AMBER, TEAL).resize((px(_KEY), px(_KEY)), Image.Resampling.LANCZOS)
    image.alpha_composite(key, (px(_PADDING), px(_PADDING)))
    draw = ImageDraw.Draw(image)
    top = (height - text_height) / 2
    for number, line in enumerate(lines):
        x, middle = float(px(left)), px(top + (number + 0.5) * _LINE)
        for text, corrected in line:
            end = x + font.getlength(text)
            if corrected:
                draw.rectangle((x, middle - px(_LINE / 2 - 1), end, middle + px(_LINE / 2 - 2)), fill=AMBER)
            colour = TEAL if corrected else _WHITE if view.runs else _QUIET
            draw.text((x, middle), text, font=font, fill=colour, anchor="lm")
            x = end
    return image


def _wrap(view: View, font: ImageFont.FreeTypeFont, width: int) -> list[list[tuple[str, bool]]]:
    """Break the text into lines at spaces. Each line is a list of pieces."""
    lines: list[list[tuple[str, bool]]] = [[]]
    used = 0.0
    for text, corrected in view.runs or (("Listening…", False),):
        for piece in text.replace(" ", "\0 \0").split("\0"):
            size = font.getlength(piece)
            if used + size > width and lines[-1]:
                lines.append([])
                used = 0.0
            if piece and (piece != " " or lines[-1]):
                lines[-1].append((piece, corrected))
                used += size
    return lines


def _panel(width: int, height: int, radius: int) -> Image.Image:
    smooth = 4
    mask = Image.new("L", (width * smooth, height * smooth))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, mask.width - 1, mask.height - 1), radius * smooth, fill=255)
    panel = Image.new("RGBA", (width, height), TEAL)
    panel.putalpha(mask.resize((width, height), Image.Resampling.LANCZOS))
    return panel
