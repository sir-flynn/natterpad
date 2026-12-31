"""Draws a page for stats_window.py, which the system Python runs and so can't draw it itself.

    python -m natterpad.linux.stats_picture SCALE WIDTH HEIGHT PAGE [ACTION ...]

It first does what was clicked, each a JSON list such as ["set", "dial", "word"]. Then it prints JSON:
{"files": ["...", ...], "state": [...], "size": [940, 652], "text": "...", "picture": "...",
"tips": [[AREA, CORNER, "..."], ...], "clicks": [[AREA, ACTION], ...]}. The files are those that the page is drawn
from, and the state is that of desktop/stats_watch.py, from before they were read. The size is in points. The pictures
are PNG files in base64, sharp at SCALE, and shrunk if a screen of WIDTH by HEIGHT points has no room for them. The
tips are those of desktop/stats_tips.py.
"""
import base64
import io
import json
import subprocess
import sys

from PIL import Image

from .. import microphones
from ..desktop.canvas import Fonts
from ..desktop.clicks import HEIGHT, WIDTH, Page
from ..desktop.pages import draw_page, perform
from ..desktop.stats_watch import saved_state, watched_files
from ..names import create_names_file
from ..styles import create_styles_file
from .default_microphone import find_all
from .programs import open_command, open_file

_FAMILIES = "Noto Sans,Liberation Sans,sans-serif"  # the first that is there; wider ones hardly fit
_USUAL = Fonts(("DejaVuSans.ttf", 0), ("DejaVuSans-Bold.ttf", 0))  # Pillow looks for them by name


def find_fonts() -> Fonts:
    """Asks fontconfig, which every desktop has."""
    try:
        return Fonts(_match("regular"), _match("bold"))
    except (OSError, ValueError, subprocess.SubprocessError):
        return _USUAL


def _match(weight: str) -> tuple[str, int]:
    found = subprocess.run(["fc-match", "--format=%{file}\n%{index}", f"{_FAMILIES}:{weight}:scalable=true"],
                           capture_output=True, text=True, timeout=10, check=True).stdout
    path, index = found.split("\n")
    return path, int(index)


def main() -> None:
    scale, width, height = map(float, sys.argv[1:4])
    page = Page(sys.argv[4])
    microphones.provide(find_all)
    problems = [perform(tuple(json.loads(action)), _open) for action in sys.argv[5:]]
    scale_down = min(1, width / WIDTH, height / HEIGHT)
    state = saved_state(page)
    screen = draw_page(page, find_fonts(), scale * scale_down, next(filter(None, problems), ""))
    print(json.dumps({"files": [str(path) for path in watched_files(page)], "state": state,
                      "size": [round(WIDTH * scale_down), round(HEIGHT * scale_down)],
                      "text": screen.text, "picture": _png(screen.picture),
                      "tips": [[tip.area, tip.corner, _png(tip.picture)] for tip in screen.tips],
                      "clicks": screen.clicks}))


def _open(what: str) -> None:
    if what == "names":
        open_file(str(create_names_file()), "")
    elif what == "styles":
        open_file(str(create_styles_file()), "")
    else:
        open_command("settings", "", stay=True)


def _png(picture: Image.Image) -> str:
    data = io.BytesIO()
    picture.save(data, "PNG")
    return base64.b64encode(data.getvalue()).decode()


if __name__ == "__main__":
    main()
