"""A row of choices, of which one can be chosen."""
from typing import NamedTuple

from ..palette import POND, QUIET, STRIPE
from .canvas import Canvas
from .clicks import Click

_HEIGHT = 28


class Pill(NamedTuple):
    name: str
    chosen: bool
    action: tuple[str, ...] | None  # what a click on it does


def draw_pills(canvas: Canvas, right: float, middle: float, pills: list[Pill], behind: str,
               fixed: bool = False) -> list[Click]:
    """behind is the colour under them. fixed is for a choice that can't be changed here."""
    widths = [max(38, 18 + 7.6 * len(pill.name)) for pill in pills]
    x, top, bottom = right - sum(widths), middle - _HEIGHT / 2, middle + _HEIGHT / 2
    canvas.box(x - 2, top - 2, right + 2, bottom + 2, behind, 16)
    clicks = []
    for pill, width in zip(pills, widths):
        area = (x, top, x + width, bottom)
        if pill.chosen:
            canvas.box(*area, QUIET if fixed else STRIPE, 14)
        if pill.action and not fixed:
            clicks.append(Click(area, pill.action))
        canvas.text(x + width / 2, middle, pill.name, 13, POND if pill.chosen else QUIET, bold=pill.chosen, align="m")
        x += width
    return clicks
