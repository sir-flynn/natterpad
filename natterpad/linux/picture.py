"""Draws the toad with NumPy, as Linux has no Pillow. In the form that the top bar takes over D-Bus."""
from collections.abc import Iterable

import numpy as np

from ..desktop.artwork import GRID, Curve, Shape, curve_points

SIZES = (16, 32, 48)
_WHOLE = 192  # drawn at this size, which each of the sizes divides, then shrunk for smooth edges


def pixmaps(shapes: Iterable[Shape]) -> dict[int, bytes]:
    """The picture in each size: rows of pixels from the top, each one alpha, red, green and blue."""
    middles = (np.arange(_WHOLE) + 0.5) * GRID / _WHOLE
    x, y = np.meshgrid(middles, middles)
    picture = np.zeros((_WHOLE, _WHOLE, 4))
    for shape in shapes:
        picture[_inside(shape, x, y)] = (255, *bytes.fromhex(shape.colour[1:])) if shape.colour else 0
    return {size: _shrink(picture, size) for size in SIZES}


def _shrink(picture: np.ndarray, size: int) -> bytes:
    step = _WHOLE // size
    small = picture.reshape(size, step, size, step, 4).mean(axis=(1, 3))
    solid = np.maximum(small[..., :1], 1) / 255  # the clear part of a pixel must not darken its colour
    small[..., 1:] /= solid
    return small.round().clip(0, 255).astype(np.uint8).tobytes()


def _inside(shape: Shape, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    if not isinstance(shape, Curve):
        return ((x - shape.x) / shape.across) ** 2 + ((y - shape.y) / shape.down) ** 2 <= 1
    points = curve_points(shape)
    if shape.width:
        pieces = zip(points, points[1:])
        return np.logical_or.reduce([_near(start, end, shape.width / 2, x, y) for start, end in pieces])
    edges = zip(points, [*points[1:], points[0]])
    return np.logical_xor.reduce([_left_of(start, end, x, y) for start, end in edges if start[1] != end[1]])


def _near(start: tuple, end: tuple, reach: float, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Within reach of the line between two points, so its ends are round."""
    across, down = end[0] - start[0], end[1] - start[1]
    along = (((x - start[0]) * across + (y - start[1]) * down) / (across ** 2 + down ** 2)).clip(0, 1)
    return (x - start[0] - along * across) ** 2 + (y - start[1] - along * down) ** 2 <= reach ** 2


def _left_of(start: tuple, end: tuple, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Whether a line to the right meets this edge. From inside a shape, it meets an odd number of them."""
    slope = (end[0] - start[0]) / (end[1] - start[1])
    return ((start[1] > y) != (end[1] > y)) & (x < start[0] + (y - start[1]) * slope)
