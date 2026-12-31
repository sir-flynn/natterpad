"""What the pages with a question share: the two answers, and centred texts."""
from typing import NamedTuple

from ..palette import POND, QUIET, REED, STRIPE, THROAT
from .canvas import Canvas
from .clicks import WIDTH, Click

_HIGH, _WIDE = 40, 140
LINE = 23


class Wording(NamedTuple):
    """Of a question whether to change something."""
    parts: tuple[tuple[str, str], ...]  # at most two: words of the question, and the text that they are about
    warnings: list[str]
    effects: list[str]  # that differ each time, so they stand out more than the notes
    notes: list[str]


def draw_answers(canvas: Canvas, top: float, yes: str, action: tuple[str, ...], advised: bool = True) -> list[Click]:
    """The action of each is the one given, and then "yes" or "no". Only a yes that is advised stands out."""
    colours = (STRIPE, POND) if advised else ()
    return [draw_button(canvas, WIDTH / 2 - _WIDE - 12, top, yes, (*action, "yes"), *colours),
            draw_button(canvas, WIDTH / 2 + 12, top, "No", (*action, "no"))]


def draw_button(canvas: Canvas, left: float, top: float, name: str, action: tuple[str, ...], colour: str = REED,
                text: str = THROAT) -> Click:
    area = (left, top, left + _WIDE, top + _HIGH)
    canvas.box(*area, colour, _HIGH / 2)
    canvas.text(left + _WIDE / 2, top + _HIGH / 2, name, 15, text, bold=True, align="m")
    return Click(area, action)


def draw_message(canvas: Canvas, heading: str, lines: tuple[str, ...]) -> str:
    canvas.text(WIDTH / 2, 236, heading, 30, THROAT, bold=True, align="m")
    draw_lines(canvas, 282, lines)
    return "\n".join([heading, *filter(None, lines)])


def draw_lines(canvas: Canvas, top: float, lines: tuple[str, ...] | list[str], colour: str = QUIET) -> None:
    for number, line in enumerate(lines):
        if line:
            canvas.text(WIDTH / 2, top + LINE * number, line, canvas.fit(line, WIDTH - 60, 15), colour, align="m")
