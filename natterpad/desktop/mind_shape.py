"""Draws a day as a shape: a circle on a usual day, wider where the thoughts flow more and narrower where less."""
import math

from ..mind import FLOW, HESITATION, PACE, VARIETY, Measure, Reading
from ..palette import LEAF, QUIET, STRIPE, THROAT
from .canvas import Canvas
from .clicks import Area
from .smooth import Smooth, ease

_ROUND = (FLOW, HESITATION, VARIETY, PACE)  # in the corners, clockwise from the top right
_RADIUS, _BULGE = 108, 0.25  # of the circle in points, and how much of it one spread from the usual adds
_MEANING = "Outside the ring is more flow than usual, inside is less."
_NEAR = 0.25  # spreads from the usual that can hardly be seen
_LAYERS = ((1.0, 0.25), (0.8, 0.3), (0.6, 0.4))  # how large each is, and how solid


def draw_shape(canvas: Canvas, panel: Area, reading: Reading) -> str:
    """Returns what it shows, for screen readers."""
    left, top, right, bottom = panel
    x, y = (left + right) / 2, top + 268
    edge = [(math.radians(angle), _reach(reading, angle)) for angle in range(361)]
    smooth = Smooth(canvas, panel)
    for size, solid in _LAYERS:
        smooth.fill([_place(x, y, angle, size * reach) for angle, reach in edge], LEAF, solid)
    smooth.dashes([_place(x, y, math.radians(angle), _RADIUS) for angle in range(0, 361, 5)], THROAT, 1.2)
    smooth.line([_place(x, y, angle, reach) for angle, reach in edge], STRIPE, 3)
    smooth.finish()
    canvas.text(x, y - 6, str(reading.score), 62, THROAT, bold=True, align="m")
    canvas.text(x, y + 36, "50 is a usual day", 12, THROAT, align="m")
    canvas.text(left + 18, top + 48, _MEANING, 12, QUIET)
    for measure, (at, down, align) in zip(_ROUND, ((right - 18, top + 84, "r"), (right - 18, bottom - 44, "r"),
                                                   (left + 18, bottom - 44, "l"), (left + 18, top + 84, "l"))):
        canvas.text(at, down, measure.name, 14, THROAT, bold=True, align=align)
        canvas.text(at, down + 18, _value(reading, measure), 12, QUIET, align=align)
    return "\n".join([_MEANING, *(f"{measure.name}: {_value(reading, measure)}{_side(reading, measure)}."
                                  for measure in _ROUND)])


def _value(reading: Reading, measure: Measure) -> str:
    value = reading.day.values.get(measure)
    return "not measured yet" if value is None else measure.unit.format(value)


def _side(reading: Reading, measure: Measure) -> str:
    """Nothing while there is no usual day to compare it with."""
    if (lean := reading.lean.get(measure)) is None:
        return ""
    return ", on the ring" if abs(lean) < _NEAR else ", outside the ring" if lean > 0 else ", inside the ring"


def _place(x: float, y: float, angle: float, reach: float) -> tuple[float, float]:
    return x + reach * math.sin(angle), y - reach * math.cos(angle)


def _reach(reading: Reading, angle: int) -> float:
    quarter, rest = divmod((angle - 45) % 360, 90)
    here, after = (reading.lean.get(_ROUND[number % 4], 0.0) for number in (quarter, quarter + 1))
    return _RADIUS * (1 + _BULGE * (here + (after - here) * ease(rest / 90)))
