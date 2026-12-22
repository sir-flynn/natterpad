"""Draws the pace of somebody who is talking, on a panel of the stats window."""
from ..pace import SHOWN, Pace, against_keyboard, against_usual
from ..palette import GRASS, LEAF, QUIET, STRIPE, THROAT
from .canvas import Canvas
from .clicks import Area

_PAD = 18
_NAME = 76  # points at the right for the name of the line
_FULL = 200  # words a minute at the top, unless somebody is faster; most people never are
_THICK = 8


def draw_pace(canvas: Canvas, panel: Area, pace: Pace, counts: dict, wpm: int) -> None:
    """counts are those of all time."""
    left, top, right, _ = panel
    left, right = left + _PAD, right - _PAD
    columns = pace.columns()
    canvas.text(left + 82, top + 24, f"in the last {SHOWN} seconds", 12, QUIET)
    canvas.text(right, top + 26, f"{columns[-1]:,} wpm", 22, STRIPE, bold=True, align="r")
    highest, base = top + 56, top + 174
    each = (base - highest) / max(_FULL, wpm, *columns)
    step = (right - _NAME - left) / SHOWN
    canvas.line(left, right - _NAME, base, GRASS)
    for number, speed in enumerate(columns):
        if speed:
            x = left + number * step
            canvas.box(x, base - max(3, speed * each), x + _THICK, base,
                       STRIPE if number == len(columns) - 1 else LEAF, 3, square_side="bottom")
    canvas.line(left, right - _NAME + 6, base - wpm * each, THROAT)
    canvas.text(right, base - wpm * each, f"typing {wpm}", 12, THROAT, align="r")
    canvas.text(left, top + 198, against_keyboard(pace, wpm), 15, THROAT, bold=True)
    canvas.text(left, top + 222, against_usual(pace, counts), 13, QUIET)
