"""What a page of the window shows, and what a click on it does."""
import logging
from collections.abc import Callable
from typing import NamedTuple

from PIL import Image

from .. import consent, microphones, open_questions, settings, stats
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click, Page, draw_tabs
from .microphone_image import draw_microphones
from .question_image import draw_question
from .settings_image import draw_settings
from .stats_screen import draw_mind_saved, draw_saved
from .stats_tips import Tip
from .suggestion_image import draw_suggestion
from .typing_speed import change_typing_speed


log = logging.getLogger(__name__)

_LONGEST = 80  # characters of a problem that fit beside the toad


class Screen(NamedTuple):
    """The areas are in the pixels of the picture."""
    picture: Image.Image
    text: str  # the same for screen readers
    tips: list[Tip]
    clicks: list[Click]


def draw_page(page: Page, fonts: Fonts, scale: float, problem: str = "", typed: str | None = None) -> Screen:
    """problem is why the last click had no effect, and typed what was typed so far after a click on a number."""
    if page is Page.STATS:
        picture, text, tips = draw_saved(fonts, scale)
        clicks = []
    else:
        picture, text, clicks = (draw_mind_saved(fonts, scale, problem) if page is Page.MIND
                                 else draw_question(fonts, scale, problem) if page is Page.QUESTION
                                 else draw_suggestion(fonts, scale, problem) if page is Page.NAMES
                                 else draw_microphones(fonts, scale, problem) if page is Page.MICROPHONES
                                 else draw_settings(fonts, scale, problem, typed))
        tips = []
    canvas = Canvas(WIDTH, HEIGHT, None, fonts, scale)
    tabs = draw_tabs(canvas, page)
    picture.paste(canvas.image, (0, 0), canvas.image)
    return Screen(picture, text, tips, [Click(tuple(edge * scale for edge in click.area), click.action)
                                        for click in (*clicks, *tabs)])


def perform(action: tuple[str, ...], open_file: Callable[[str], None]) -> str:
    """Returns why it had no effect, if so. open_file is given "names", "styles" or "settings".

    Never raises for a bad file.
    """
    try:
        match action:
            case "set", name, value:
                settings.change(name, value)
            case "typing", change:
                return change_typing_speed(change)
            case "feel", feeling:
                stats.remember_feeling(int(feeling))
            case "answer", "yes":
                consent.accept()
            case "answer", _:
                consent.decline()
            case "microphone", "":
                consent.choose(None)
            case "microphone", id:
                microphone = next((there for there in microphones.present() if there.id == id), None)
                if not microphone:
                    return "That microphone is no longer connected."
                consent.choose(microphone)
            case "suggestion", "next":
                open_questions.go_on()
            case "suggestion", number, answer:
                open_questions.answer(number, answer == "yes")
            case "open", what:
                open_file(what)
    except ValueError as err:
        log.warning("a click had no effect: %s", type(err).__name__)
        if action[0] == "suggestion":
            return f"That didn't work: {err}"[:_LONGEST]
        if action[0] in ("typing", "feel"):
            return "The stats file is damaged. To start again, run natterpad stats --reset in a terminal."
        return "The settings file is damaged. To start again, run natterpad settings reset in a terminal."
    except OSError as err:
        log.warning("a click had no effect: %s", type(err).__name__)
        return f"That didn't work: {err.strerror or err}"[:_LONGEST]
    return ""
