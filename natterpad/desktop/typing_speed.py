"""The user's own typing speed on the settings page. It is kept with the stats, which it is there for."""
from .. import stats
from ..palette import GRASS, POND, QUIET, THROAT
from .canvas import Canvas
from .clicks import Click

_STEP, _SLOWEST, _FASTEST = 5, 5, 250
_BUTTON, _HEIGHT, _VALUE = 30, 22, 76  # points


def typing_speed() -> str:
    speed = _load()
    return f"{speed} wpm" if speed else "unknown"


def change_typing_speed(change: str) -> str:
    """To a number, or "up" or "down" from what is saved now, as several clicks can come before the next drawing.

    Returns why it can't be. Raises ValueError for a bad file.
    """
    speed = round(stats.load()["wpm"])
    if change in ("up", "down"):
        stats.remember_wpm(_next(speed, change) or speed)
    elif change.isdecimal() and _SLOWEST <= int(change) <= _FASTEST:
        stats.remember_wpm(int(change))
    else:
        return f"A typing speed is a number from {_SLOWEST} to {_FASTEST}."
    return ""


def draw_typing_speed(canvas: Canvas, right: float, middle: float, typed: str | None) -> list[Click]:
    """A button for less and one for more. The speed between them can be clicked, and is typed then."""
    speed, clicks = _load(), []
    minus, plus = right - 2 * _BUTTON - _VALUE, right - _BUTTON
    value = (minus + _BUTTON + 2, middle - _HEIGHT / 2, plus - 2, middle + _HEIGHT / 2)
    if typed is not None:
        canvas.box(*value, POND, 6)
    canvas.text((minus + _BUTTON + plus) / 2, middle, typing_speed() if typed is None else f"{typed}|", 14, THROAT,
                bold=True, align="m")
    if not speed:
        return []
    clicks.append(Click(value, ("ask", "typing")))
    for x, sign, direction in ((minus, "–", "down"), (plus, "+", "up")):
        possible = _next(speed, direction)
        area = (x, middle - _HEIGHT / 2, x + _BUTTON, middle + _HEIGHT / 2)
        canvas.box(*area, GRASS, 11)
        canvas.text(x + _BUTTON / 2, middle, sign, 15, THROAT if possible else QUIET, bold=True, align="m")
        if possible:
            clicks.append(Click(area, ("typing", direction)))
    return clicks


def _load() -> int:
    """0 if the file is damaged."""
    try:
        return round(stats.load()["wpm"])
    except (OSError, ValueError, OverflowError):
        return 0


def _next(speed: int, direction: str) -> int:
    """The next multiple of _STEP, or 0 beyond the last one."""
    wanted = (speed - 1) // _STEP * _STEP if direction == "down" else (speed // _STEP + 1) * _STEP
    return wanted if _SLOWEST <= wanted <= _FASTEST else 0
