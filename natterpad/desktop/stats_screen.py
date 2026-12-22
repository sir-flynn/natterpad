"""The saved figures as the stats window shows them."""
from datetime import date

from PIL import Image

from ..config import STATS_FILE
from ..dashboard import render
from ..stats import load
from .canvas import Fonts
from .stats_image import draw_message, draw_stats


def draw_saved(fonts: Fonts, scale: float) -> tuple[Image.Image, str]:
    """The picture, and the same as text for screen readers."""
    today = date.today()
    try:
        data = load()
        return draw_stats(data, today, fonts, scale), render(data, today)
    except (ValueError, ArithmeticError, RecursionError):  # not a stats file, or impossible figures
        title, text = "The stats file is damaged", str(STATS_FILE)
        return draw_message(title, text, fonts, scale), f"{title}: {text}"
