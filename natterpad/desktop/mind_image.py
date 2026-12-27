"""Draws the page about how somebody's thoughts flow, and its text for screen readers."""
from datetime import date, timedelta

from PIL import Image

from ..feeling import WINDOW, feeling_in_words
from ..mind import HESITATION, NEEDED, Reading, measured_days, read
from ..mind_words import Insight, title, today_in_words, trend_in_words
from ..palette import GRASS, LEAF, POND, QUIET, REED, STRIPE, THROAT
from ..settings import is_on, overridden
from ..stats import FEELINGS
from .artwork import toad
from .canvas import Canvas, Fonts
from .clicks import HEIGHT, WIDTH, Click
from .icon import draw_shapes
from .mind_shape import draw_shape
from .pills import Pill, draw_pills
from .smooth import Smooth, curve

_EDGE, _GAP, _PAD, _TOP = 22, 14, 18, 132
_PANEL = (WIDTH - 2 * _EDGE - _GAP) / 2
_RIGHT, _BOTTOM = _EDGE + _PANEL + _GAP, HEIGHT - 20
_LOWER = 372  # where the second panel on the right starts
_DAYS = 14
_CAVEAT = "Compared with your own usual days. It says nothing about your health."
_ABOUT = (
    "This page can show how your thoughts flow from day to day: how fast you talk, how much you say in one go,",
    "how much you hesitate, and how varied your words are. You can also tell it how your mind feels.",
    "",
    "For that, Natterpad has to save numbers about your silences and words, and your answers. They can hint at",
    "how you are feeling, so this is off until you turn it on. All of it stays on this computer, and what you said",
    "is never saved.",
    "Your last 50 words stay in memory as numbers, until you haven't talked for a minute.",
    "",
    "You can turn it off again in the settings. That keeps what was saved: only a reset of your stats deletes it.",
)


def draw_mind(data: dict, today: date, fonts: Fonts, scale: float,
              problem: str) -> tuple[Image.Image, str, list[Click]]:
    """The picture, its text, and what can be clicked, in points."""
    canvas = Canvas(WIDTH, HEIGHT, POND, fonts, scale)
    if not (is_on("mind") and is_on("stats")):
        return canvas.image, *_ask(canvas, problem)
    felt, clicks = _ask_feeling(canvas, data.get("feelings", {}).get(today.isoformat(), 0))
    days = measured_days(data, today)
    readings = read(days)
    if not readings:
        left = NEEDED - len(days)
        text = _message(canvas, "Getting to know you", [
            f"It takes {left} more {'day' if left == 1 else 'days'} with ten phrases or more to know what is usual for "
            "you."])
        return canvas.image, "\n".join([text, felt]), clicks
    link = feeling_in_words(measured_days(data, today, WINDOW))
    return canvas.image, "\n".join([_page(canvas, readings, link, today), felt]), clicks


def _ask_feeling(canvas: Canvas, now: int) -> tuple[str, list[Click]]:
    """What they said today, 0 for nothing yet. A second click on it takes it back."""
    question = "How does your mind feel today?"
    canvas.text(WIDTH - _EDGE - 4, 70, question, 13, THROAT, bold=True, align="r")
    clicks = draw_pills(canvas, WIDTH - _EDGE - 2, 98, [
        Pill(name, number == now, ("feel", "0" if number == now else str(number)))
        for number, name in enumerate(FEELINGS, 1)], REED)
    return f"{question} {FEELINGS[now - 1] if now else 'Not told yet'}.", clicks


def _message(canvas: Canvas, heading: str, lines: list[str]) -> str:
    canvas.picture((WIDTH - 130) / 2, 70, draw_shapes(toad(), canvas.px(130)))
    canvas.text(WIDTH / 2, 236, heading, 30, THROAT, bold=True, align="m")
    for number, line in enumerate(lines):
        canvas.text(WIDTH / 2, 282 + 23 * number, line, 15, QUIET, align="m")
    return "\n".join([heading, *filter(None, lines)])


def _ask(canvas: Canvas, problem: str) -> tuple[str, list[Click]]:
    lines = [*_ABOUT, "", problem or ("Counting your words is off, and this needs it. Turn it on in the settings first."
                                      if not is_on("stats") else "")]
    text = _message(canvas, "How do your thoughts flow?", lines)
    if overridden("mind") or not is_on("stats"):
        return text, []
    area = (WIDTH / 2 - 70, 536, WIDTH / 2 + 70, 572)
    canvas.box(*area, STRIPE, 18)
    canvas.text(WIDTH / 2, 554, "Turn it on", 15, POND, bold=True, align="m")
    return text, [Click(area, ("set", "mind", "on"))]


def _page(canvas: Canvas, readings: list[Reading], link: Insight | None, today: date) -> str:
    newest, trend = readings[-1], trend_in_words(readings[-_DAYS:])
    said = today_in_words(newest, 2) + [link] if link else today_in_words(newest, 3)
    when = "Today" if newest.day.when == today else f"{newest.day.when:%A} {newest.day.when.day} {newest.day.when:%B}"
    heading, below = title(newest.score), f"{when}, from {newest.day.phrases:,} phrases"
    canvas.picture(_EDGE, 26, draw_shapes(toad(), canvas.px(78)))
    canvas.text(_EDGE + 96, 53, heading, 34, THROAT, bold=True)
    canvas.text(_EDGE + 97, 88, below, 16, QUIET)
    _panel(canvas, _EDGE, _TOP, _BOTTOM, "The shape of your day", "the ring is your usual day")
    shape = draw_shape(canvas, (_EDGE, _TOP, _EDGE + _PANEL, _BOTTOM), newest)
    _panel(canvas, _RIGHT, _TOP, _LOWER - _GAP, "What stands out", "")
    for number, insight in enumerate(said):
        _insight(canvas, _TOP + 58 + 52 * number, insight)
    canvas.text(_RIGHT + _PAD, _LOWER - _GAP - 18, _CAVEAT, 12, QUIET)
    _panel(canvas, _RIGHT, _LOWER, _BOTTOM, "Your last two weeks", _since(readings[-_DAYS:]))
    _insight(canvas, _LOWER + 54, trend)
    _draw_days(canvas, readings, today)
    return "\n".join([f"{heading}: {newest.score}, where 50 is a usual day. {below}.",
                      *(" ".join(insight) for insight in (*said, trend)), shape, _CAVEAT])


def _since(readings: list[Reading]) -> str:
    """When all of the measures began, if that was in between, as only the flow was saved before."""
    first = next((reading.day.when for reading in readings if HESITATION in reading.day.values), None)
    return f"all but the flow since {first.day} {first:%b}" if first and first != readings[0].day.when else ""


def _panel(canvas: Canvas, left: float, top: float, bottom: float, heading: str, hint: str) -> None:
    canvas.box(left, top, left + _PANEL, bottom, REED, 12)
    canvas.text(left + _PAD, top + 24, heading, 15, THROAT, bold=True)
    canvas.text(left + _PANEL - _PAD, top + 24, hint, 12, QUIET, align="r")


def _insight(canvas: Canvas, middle: float, insight: Insight) -> None:
    canvas.text(_RIGHT + _PAD, middle, insight[0], 15, STRIPE, bold=True)
    canvas.text(_RIGHT + _PAD, middle + 21, insight[1], 13, THROAT)


def _draw_days(canvas: Canvas, readings: list[Reading], today: date) -> None:
    """The score of each day. The line goes straight on over days without one."""
    left, right, top, base = _RIGHT + 30, _RIGHT + _PANEL - 30, _LOWER + 118, _BOTTOM - 36
    first = today - timedelta(days=_DAYS - 1)

    def place(reading: Reading) -> tuple[float, float]:
        return (left + (right - left) * (reading.day.when - first).days / (_DAYS - 1),
                base - (base - top) * (reading.score - 10) / 80)

    points = [place(reading) for reading in readings if reading.day.when >= first]
    usual = (top + base) / 2
    canvas.line(left, right, base, GRASS)
    middle = left + (right - left) * 7 / (_DAYS - 1)
    for when, x in ((first, left), (first + timedelta(days=7), middle), (today, right)):
        canvas.text(x, base + 16, "Today" if when == today else f"{when.day} {when:%b}", 12, QUIET, align="m")
    smooth = Smooth(canvas, (_RIGHT, _LOWER + 84, _RIGHT + _PANEL, base))
    if len(points) > 1:
        bent = curve(points)
        smooth.fill([(points[0][0], base), *bent, (points[-1][0], base)], LEAF, 0.35)
        smooth.line(bent, LEAF, 3)
    smooth.dashes([(left + (right - left) * part / 60, usual) for part in range(61)], THROAT, 1.2)
    if points:
        smooth.dot(points[-1], 6, STRIPE, REED)
    smooth.finish()
    if points:
        canvas.text(points[-1][0], points[-1][1] - 17, str(readings[-1].score), 14, THROAT, bold=True, align="m")
