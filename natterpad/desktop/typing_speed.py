"""The user's own typing speed on the settings page. It is kept with the stats, which it is there for."""
from .. import stats
from ..palette import GRASS, QUIET, THROAT
from .canvas import Canvas
from .clicks import Click

_STEP, _SLOWEST, _FASTEST = 5, 5, 250
_BUTTON, _HEIGHT, _VALUE = 30, 22, 76  # points


def typing_speed() -> str:
    try:
        return f"{stats.load()['wpm']} wpm"
    except (OSError, ValueError):
        return "unknown"


def draw_typing_speed(canvas: Canvas, right: float, middle: float) -> list[Click]:
    """A button for less and one for more, with the speed between them."""
    value, clicks = typing_speed(), []
    minus, plus = right - 2 * _BUTTON - _VALUE, right - _BUTTON
    canvas.text((minus + _BUTTON + plus) / 2, middle, value, 14, THROAT, bold=True, align="m")
    if value == "unknown":
        return []
    speed = int(value.split()[0])
    for x, sign, wanted in ((minus, "–", (speed - 1) // _STEP * _STEP), (plus, "+", (speed // _STEP + 1) * _STEP)):
        possible = _SLOWEST <= wanted <= _FASTEST
        area = (x, middle - _HEIGHT / 2, x + _BUTTON, middle + _HEIGHT / 2)
        canvas.box(*area, GRASS, 11)
        canvas.text(x + _BUTTON / 2, middle, sign, 15, THROAT if possible else QUIET, bold=True, align="m")
        if possible:
            clicks.append(Click(area, ("typing", str(wanted))))
    return clicks
