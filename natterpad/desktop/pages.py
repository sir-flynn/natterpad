"""What a page of the window shows, and what a click on it does."""
from collections.abc import Callable
from typing import NamedTuple

from PIL import Image

from .. import settings
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click, Page, draw_tabs
from .settings_image import draw_settings
from .stats_screen import draw_saved
from .stats_tips import Tip


class Screen(NamedTuple):
    """The areas are in the pixels of the picture."""
    picture: Image.Image
    text: str  # the same for screen readers
    tips: list[Tip]
    clicks: list[Click]


def draw_page(page: Page, fonts: Fonts, scale: float) -> Screen:
    if page is Page.STATS:
        picture, text, tips = draw_saved(fonts, scale)
        clicks = []
    else:
        picture, text, clicks = draw_settings(fonts, scale)
        tips = []
    canvas = Canvas(WIDTH, HEIGHT, None, fonts, scale)
    tabs = draw_tabs(canvas, page)
    picture.paste(canvas.image, (0, 0), canvas.image)
    return Screen(picture, text, tips, [Click(tuple(edge * scale for edge in click.area), click.action)
                                        for click in (*clicks, *tabs)])


def perform(action: tuple[str, ...], page: Page, open_file: Callable[[str], None]) -> Page:
    """Returns the page to show next. open_file is given "names" or "settings"."""
    match action:
        case "page", name:
            return Page(name)
        case "set", name, value:
            settings.change(name, value)
        case "open", what:
            open_file(what)
    return page
