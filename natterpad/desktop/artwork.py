"""The shapes of the toad and the microphone, as plain numbers. Everything is in a 64 by 64 square.

The icons draw them with Pillow, or on Linux with NumPy, and docs/images/generate.py writes them as SVG.
"""
from typing import NamedTuple

from ..palette import ALARM, ASLEEP, EYE, LEAF, MOSS, POND, STRIPE, THROAT
from .look import Look

GRID = 64  # the square that the shapes are drawn in
_BEND = 24  # straight pieces in each curve

Point = tuple[float, float]


class Ellipse(NamedTuple):
    x: float
    y: float
    across: float  # radius
    down: float
    colour: str | None  # None clears what is underneath


class Curve(NamedTuple):
    """Steps are straight lines if they have one point, and cubic curves if they have three."""
    start: Point
    steps: tuple[tuple[Point, ...], ...]
    colour: str
    width: float = 0  # a round-ended line this thick, or a filled shape if 0


Shape = Ellipse | Curve


def _dot(x: float, y: float, radius: float, colour: str | None) -> Ellipse:
    return Ellipse(x, y, radius, radius, colour)


def toad(skin: str = LEAF) -> tuple[Shape, ...]:
    """The whole toad in mid-call, for anything large enough to show it."""
    return (
        _dot(32, 46, 16, THROAT),
        Curve((41, 55), (((38.7, 57.4), (35.4, 58.7), (32, 58.5)),), "#ffffff", 3.5),
        _dot(15.5, 17, 12, skin), _dot(48.5, 17, 12, skin),
        Curve((32, 15), (((49, 15), (62, 23), (62, 34)), ((62, 39), (58, 41), (53, 40)),
                         ((39, 36.7), (25, 36.7), (11, 40)), ((6, 41), (2, 39), (2, 34)),
                         ((2, 23), (15, 15), (32, 15))), skin),
        Curve((30, 15), (((34, 15),), ((35, 26),), ((33, 27.7), (31, 27.7), (29, 26))), STRIPE),
        _dot(15.5, 17, 8.5, EYE), _dot(48.5, 17, 8.5, EYE),
        Ellipse(16.5, 17.5, 6, 4.6, POND), Ellipse(47.5, 17.5, 6, 4.6, POND),
        _dot(18.5, 16, 1.7, "#ffffff"), _dot(49.5, 16, 1.7, "#ffffff"),
        _dot(26, 27, 1.2, POND), _dot(38, 27, 1.2, POND),
        Curve((7, 31), (((23.7, 36.3), (40.3, 36.3), (57, 31)),), POND, 2.8),
    )


def small_toad(look: Look) -> tuple[Shape, ...]:
    """Bold enough for 16 pixels, where each pixel is 4 wide. Every state has its own outline or eyes."""
    if look is Look.LISTENING:
        return (*_face(MOSS, 0, awake=True), _dot(32, 43, 21, MOSS), _dot(32, 43, 17, THROAT))
    if look is Look.BUSY:
        return _face(ASLEEP, 12, awake=False)
    if look is Look.READY:
        return (*_face(MOSS, 12, awake=True), _smile(12))
    return (*_face(MOSS, 4, awake=True), _dot(46, 46, 20, None), _dot(46, 46, 17, ALARM),
            Curve((46, 37), (((46, 46.5),),), "#ffffff", 6), _dot(46, 55, 3.4, "#ffffff"))


def _face(skin: str, top: float, awake: bool) -> tuple[Shape, ...]:
    eyes = [(_dot(x, top + 15, 9, EYE), _dot(x, top + 15, 4.5, POND)) if awake else
            (Curve((x - 6, top + 16), (((x - 3, top + 20), (x + 3, top + 20), (x + 6, top + 16)),), "#ffffff", 4.5),)
            for x in (16, 48)]
    return (
        _dot(16, top + 14, 14, skin), _dot(48, top + 14, 14, skin),
        Curve((32, top + 10), (((50, top + 10), (64, top + 18), (64, top + 30)),
                               ((64, top + 40), (54, top + 41), (46, top + 41)), ((18, top + 41),),
                               ((10, top + 41), (0, top + 40), (0, top + 30)),
                               ((0, top + 18), (14, top + 10), (32, top + 10))), skin),
        *(shape for eye in eyes for shape in eye),
    )


def _smile(top: float) -> Curve:
    return Curve((12, top + 29), (((24, top + 34), (40, top + 34), (52, top + 29)),), POND, 4)


MICROPHONE: tuple[Shape, ...] = (
    Curve((32, 16), (((32, 28),),), POND, 22),
    Curve((13, 30), (((13, 55), (51, 55), (51, 30)),), POND, 6.5),
    Curve((32, 49), (((32, 58),),), POND, 6.5),
)


def curve_points(curve: Curve) -> list[Point]:
    """The corners of the straight pieces that stand in for it."""
    points = [curve.start]
    for step in curve.steps:
        if len(step) == 1:
            points.append(step[0])
            continue
        corners = (points[-1], *step)
        for part in range(1, _BEND + 1):
            t = part / _BEND
            weights = ((1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3)
            points.append(tuple(sum(weight * corner[axis] for weight, corner in zip(weights, corners))
                                for axis in (0, 1)))
    return points
