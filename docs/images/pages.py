"""Draws the two pictures of the app's window in the README, with made-up numbers.

Run it from the folder of the repo, on Linux:

    uv run python -m docs.images.pages
"""
import random
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

from natterpad.desktop import mind_image
from natterpad.desktop.canvas import Canvas, Fonts
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page, draw_tabs
from natterpad.desktop.mind_image import draw_mind
from natterpad.desktop.stats_image import draw_stats
from natterpad.linux.stats_picture import find_fonts
from natterpad.pace import Pace

_TODAY = date(2026, 12, 18)
_SCALE = 1.5
_WPM = 60


def _day(chances: random.Random, number: int) -> dict:
    phrases = chances.randint(40, 140)
    words = round(phrases * (15 + number * 0.6 + chances.gauss(0, 1.5)))
    talked = 60 * words / (165 + chances.gauss(0, 6))
    return {"phrases": phrases, "typed": words, "spoken": words, "characters": 5 * words, "fillers": 9,
            "corrected": phrases // 4, "retyped": 200,
            "seconds": 60 * words / (128 + number + chances.gauss(0, 5)), "longest": 74, "said": words,
            "talked": talked, "silent": talked * (0.3 - number * 0.01 + chances.gauss(0, 0.02)), "spans": words,
            "different": words * chances.gauss(34, 1.5)}


def _save(picture, page: Page, fonts: Fonts, name: str) -> None:
    tabs = Canvas(WIDTH, HEIGHT, None, fonts, _SCALE)
    draw_tabs(tabs, page)
    picture.paste(tabs.image, (0, 0), tabs.image)
    picture.quantize(128).save(Path(__file__).with_name(name), optimize=True)


def main() -> None:
    chances, fonts = random.Random(7), find_fonts()
    days = {(_TODAY - timedelta(days=13 - number)).isoformat(): _day(chances, number) for number in range(14)}
    feelings = {day: 3 if number > 8 else 2 for number, day in enumerate(days)}
    hours = [0] * 8 + [420, 1900, 2600, 2100, 700, 1500, 2300, 1700, 1200, 500, 200, 0, 300, 150, 0, 0]
    each = [0 if second in (17, 18, 19) else chances.choice((1, 2, 3, 3, 4)) for second in range(38)]
    data = {"days": days, "hours": hours, "wpm": _WPM, "usual": 138, "feelings": feelings,
            "pace": Pace(sum(each), len(each), each)}
    _save(draw_stats(data, _TODAY, fonts, _SCALE), Page.STATS, fonts, "stats-window.png")
    with mock.patch.object(mind_image, "is_on", return_value=True):
        picture = draw_mind(data, _TODAY, fonts, _SCALE, "")
    print(picture[1])
    _save(picture[0], Page.MIND, fonts, "mind-window.png")


if __name__ == "__main__":
    main()
