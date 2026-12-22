"""The saved figures as the stats window shows them."""
from datetime import date, datetime
from typing import NamedTuple

from PIL import Image

from ..config import STATS_FILE
from ..dashboard import render
from ..live_count import with_live
from ..pace import against_keyboard
from ..stats import load
from .canvas import Fonts
from .clicks import Click
from .mind_image import draw_mind
from .stats_image import draw_message, draw_stats
from .stats_tips import Tip, draw_tips

_DAMAGED = (ValueError, ArithmeticError, RecursionError)  # not a stats file, or impossible figures


class StatsScreen(NamedTuple):
    picture: Image.Image
    text: str  # the same for screen readers
    tips: list[Tip]


def draw_saved(fonts: Fonts, scale: float) -> StatsScreen:
    now = datetime.now()
    today = now.date()
    try:
        data = with_live(load(), now)
        text = render(data, today)
        if pace := data.get("pace"):
            text = f"{pace.columns()[-1]} words a minute. {against_keyboard(pace, data['wpm'])}.\n{text}"
        return StatsScreen(draw_stats(data, today, fonts, scale), text,
                           draw_tips(data, today, fonts, scale))
    except _DAMAGED:
        return StatsScreen(*_damaged(fonts, scale), [])


def draw_mind_saved(fonts: Fonts, scale: float, problem: str) -> tuple[Image.Image, str, list[Click]]:
    try:
        return draw_mind(load(), date.today(), fonts, scale, problem)
    except _DAMAGED:
        return *_damaged(fonts, scale), []


def _damaged(fonts: Fonts, scale: float) -> tuple[Image.Image, str]:
    title, text = "The stats file is damaged", str(STATS_FILE)
    return draw_message(title, text, fonts, scale), f"{title}: {text}"
