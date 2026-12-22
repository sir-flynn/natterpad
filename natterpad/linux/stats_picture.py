"""Draws the stats for stats_window.py, which the system Python runs and so can't draw them itself.

    python -m natterpad.linux.stats_picture SCALE WIDTH HEIGHT

It prints JSON: {"file": "...", "state": [...], "size": [940, 608], "text": "...", "picture": "...", "tips": [[AREA,
CORNER, "..."], ...]}. The file is where the figures are saved, and the state is that of desktop/stats_watch.py, from
before they were read. The size is in points. The pictures are PNG files in base64, sharp at SCALE, and shrunk if a
screen of WIDTH by HEIGHT points has no room for them. The tips are those of desktop/stats_tips.py.
"""
import base64
import io
import json
import subprocess
import sys

from PIL import Image

from ..config import STATS_FILE
from ..desktop.canvas import Fonts
from ..desktop.stats_image import HEIGHT, WIDTH
from ..desktop.stats_screen import draw_saved
from ..desktop.stats_watch import saved_state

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
    scale, width, height = map(float, sys.argv[1:])
    scale_down = min(1, width / WIDTH, height / HEIGHT)
    state = saved_state()
    screen = draw_saved(find_fonts(), scale * scale_down)
    print(json.dumps({"file": str(STATS_FILE), "state": state,
                      "size": [round(WIDTH * scale_down), round(HEIGHT * scale_down)],
                      "text": screen.text, "picture": _png(screen.picture),
                      "tips": [[tip.area, tip.corner, _png(tip.picture)] for tip in screen.tips]}))


def _png(picture: Image.Image) -> str:
    data = io.BytesIO()
    picture.save(data, "PNG")
    return base64.b64encode(data.getvalue()).decode()


if __name__ == "__main__":
    main()
