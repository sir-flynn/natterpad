"""What a page of the window shows, and what a click on it does."""
import logging
from collections.abc import Callable
from typing import NamedTuple

from PIL import Image

from .. import settings
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click, Page, draw_tabs
from .settings_image import draw_settings
from .stats_screen import draw_mind_saved, draw_saved
from .stats_tips import Tip
from .typing_speed import change_typing_speed


log = logging.getLogger(__name__)

_LONGEST = 80  # characters of a problem that fit beside the toad


class Screen(NamedTuple):
    """The areas are in the pixels of the picture."""
    picture: Image.Image
    text: str  # the same for screen readers
    tips: list[Tip]
    clicks: list[Click]


def draw_page(page: Page, fonts: Fonts, scale: float, problem: str = "") -> Screen:
    """problem is why the last click had no effect."""
    if page is Page.STATS:
        picture, text, tips = draw_saved(fonts, scale)
        clicks = []
    else:
        draw = draw_mind_saved if page is Page.MIND else draw_settings
        picture, text, clicks = draw(fonts, scale, problem)
        tips = []
    canvas = Canvas(WIDTH, HEIGHT, None, fonts, scale)
    tabs = draw_tabs(canvas, page)
    picture.paste(canvas.image, (0, 0), canvas.image)
    return Screen(picture, text, tips, [Click(tuple(edge * scale for edge in click.area), click.action)
                                        for click in (*clicks, *tabs)])


def perform(action: tuple[str, ...], open_file: Callable[[str], None]) -> str:
    """Returns why it had no effect, if so. open_file is given "names" or "settings". Never raises for a bad file."""
    try:
        match action:
            case "set", name, value:
                settings.change(name, value)
            case "typing", direction:
                change_typing_speed(direction)
            case "open", what:
                open_file(what)
    except ValueError as err:
        log.warning("a click had no effect: %s", err)
        if action[0] == "typing":
            return "The stats file is damaged. To start again, run natterpad stats --reset in a terminal."
        return "The settings file is damaged. To start again, run natterpad settings reset in a terminal."
    except OSError as err:
        log.warning("a click had no effect: %s", err)
        return f"That didn't work: {err.strerror or err}"[:_LONGEST]
    return ""
