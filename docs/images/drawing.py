"""Text, the toad, the keypad and the frame that the README pictures share. Used by generate.py."""
import sys
from pathlib import Path

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1]))  # for the app's own artwork

from natterpad.desktop.artwork import Curve, toad  # noqa: E402
from natterpad.palette import LEAF, POND, STRIPE, THROAT, TOAD  # noqa: E402

LIGHT = dict(panel="#D7E0B0", ink=POND, soft="#4F5738", body="#9BA57A", edge="#6F7A4E", cap="#FBF9EE",
             window="#FFFFFF", frame=TOAD, held=STRIPE, caret=TOAD, mark=STRIPE, skin="#6F8A2A")
DARK = dict(panel=POND, ink=THROAT, soft="#B4BD85", body="#8F9870", edge="#5E6743", cap="#F4F1E0",
            window="#14190A", frame=STRIPE, held=STRIPE, caret=STRIPE, mark=TOAD, skin=LEAF)
KEY_INK = POND  # also the voice on the held key's yellow ribbon

TYPED = ("Recursive", dict(MONO=1, CASL=0, wght=520, slnt=0, CRSV=0))
SPOKEN = ("Recursive", dict(MONO=0, CASL=1, wght=560, slnt=-13, CRSV=1))
PLAIN = ("NunitoSans", dict(wght=600))
BOLD = ("NunitoSans", dict(wght=850))
TITLE = ("Grandstander", dict(wght=800))
FACES = {}
fonts = {}


def load_fonts(folder):
    for name in ("Grandstander", "NunitoSans", "Recursive"):
        FACES[name] = hb.Face(hb.Blob.from_file_path(Path(folder, f"{name}.ttf")))


def get_font(style):
    face, axes = style
    key = (face, *axes.items())
    if key not in fonts:
        fonts[key] = hb.Font(FACES[face])
        fonts[key].set_variations(axes)
    return fonts[key]


def glyphs(text, size, style):
    """[(char index, x, path data)], width. Paths are in pixels with the baseline at 0."""
    font = get_font(style)
    buf = hb.Buffer()
    buf.add_str(text)
    buf.guess_segment_properties()
    hb.shape(font, buf, {"liga": False, "dlig": False, "calt": False})
    k, x, out = size / font.face.upem, 0.0, []
    for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
        pen = SVGPathPen(None, ntos=lambda v: f"{v:.1f}".rstrip("0").rstrip("."))
        moved = Scaled(pen, k, x + pos.x_offset * k)
        font.draw_glyph_with_pen(info.codepoint, moved)
        out.append((info.cluster, x, pen.getCommands()))
        x += pos.x_advance * k
    return out, x


class Scaled:
    def __init__(self, pen, k, dx):
        self.pen, self.k, self.dx = pen, k, dx

    def _p(self, pts):
        return [(x * self.k + self.dx, -y * self.k) for x, y in pts]

    def moveTo(self, p): self.pen.moveTo(*self._p([p]))
    def lineTo(self, p): self.pen.lineTo(*self._p([p]))
    def curveTo(self, *p): self.pen.curveTo(*self._p(p))
    def qCurveTo(self, *p): self.pen.qCurveTo(*self._p(p))
    def closePath(self): self.pen.closePath()
    def endPath(self): self.pen.endPath()


def width(text, size, style):
    return glyphs(text, size, style)[1]


def text(x, y, s, size, style, fill, attr=""):
    d = "".join(g[2] for g in glyphs(s, size, style)[0])
    return f'<path {attr} transform="translate({x:.1f} {y:.1f})" fill="{fill}" d="{d}"/>'


def rect(x, y, w, h, r, fill, attr=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}" {attr}/>'


# ---------- toad ----------
def resting_toad(skin):
    """The same toad with its throat flat and its eyes closed."""
    awake = toad(skin)
    body = [shape for shape in awake if shape.colour == skin]
    stripe = next(shape for shape in awake if shape.colour == STRIPE)
    nostrils = [shape for shape in awake if not isinstance(shape, Curve) and shape.across < 1.5]
    lids = [Curve((x - 6.5, 17), (((x - 3, 21.5), (x + 3, 21.5), (x + 6.5, 17)),), POND, 2.8) for x in (15.5, 48.5)]
    return [*body, stripe, *nostrils, *lids, awake[-1]]


def draw_toad(c, x, y, size, resting=False):
    parts = []
    for shape in resting_toad(c["skin"]) if resting else toad(c["skin"]):
        if isinstance(shape, Curve):
            steps = "".join(("C" if len(step) == 3 else "L") + " ".join(f"{px:g},{py:g}" for px, py in step)
                            for step in shape.steps)
            paint = (f'fill="none" stroke="{shape.colour}" stroke-width="{shape.width}" stroke-linecap="round"'
                     if shape.width else f'fill="{shape.colour}"')
            parts.append(f'<path d="M{shape.start[0]:g},{shape.start[1]:g}{steps}" {paint}/>')
        else:
            parts.append(f'<ellipse cx="{shape.x:g}" cy="{shape.y:g}" rx="{shape.across:g}" ry="{shape.down:g}" '
                         f'fill="{shape.colour}"/>')
    return f'<g transform="translate({x} {y}) scale({size / 64:g})">{"".join(parts)}</g>'


# ---------- keypad ----------
ICONS = {
    "mic": '<rect x="-7" y="-17" width="14" height="22" rx="7"/><path d="M-13-1a13 13 0 0 0 26 0M0 12v7"/>',
    "confirm": '<path d="M-14 1l9 10L14-10"/>',
    "cancel": '<path d="M-11-11l22 22M11-11l-22 22"/>',
}
KEYS = ("mic", "confirm", "cancel")


def keypad(c, x, y, s=1.0, held=True, mic_class="", notch=True):
    """A plain schematic 124 wide and 460 tall: sound slots, knob, then three keys."""
    o = [f'<g transform="translate({x} {y}) scale({s})">', rect(0, 0, 124, 460, 22, c["body"])]
    for i in range(5):
        o.append(rect(30 + i * 14, 18, 8, 22, 4, c["edge"]))
    o.append(f'<circle cx="62" cy="104" r="50" fill="{c["edge"]}"/><circle cx="62" cy="100" r="48" fill="{c["cap"]}"/>')
    if notch:
        o.append(f'<path d="M62 60v18" stroke="{KEY_INK}" stroke-width="6" stroke-linecap="round"/>')
    o.append(rect(16, 168, 92, 276, 14, c["edge"]))
    for i, name in enumerate(KEYS):
        ky = 172 + i * 90
        icon = (f'<g transform="translate(62 {ky + 42}) scale(1.15)" fill="none" stroke="{KEY_INK}" '
                f'stroke-width="5" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</g>')
        o.append(rect(20, ky, 84, 88, 12, c["cap"]))
        if name == "mic" and held:
            o.append(rect(20, ky, 84, 88, 12, c["held"], mic_class))
        o.append(icon)
    o.append("</g>")
    return "".join(o)


MIC_Y = 216  # middle of the mic key, from the top of the keypad


def bars(x0, x1, cy, seed, height, fill):
    """Voice strokes between x0 and x1. A pause is a run of dots."""
    out = []
    step = 9
    count = max(1, int((x1 - x0) // step))
    for i in range(count):
        wave = abs(((i * 7 + seed * 5) % 11) - 5) / 5
        arch = 1 - abs((i + .5) / count * 2 - 1) ** 3
        h = 5 + height * (0.25 + 0.75 * wave) * arch
        out.append(rect(x0 + i * step + 2, cy - h / 2, 5, h, 2.5, fill))
    return "".join(out)


def dots(x0, x1, cy, fill):
    return "".join(rect(x, cy - 2.5, 5, 5, 2.5, fill) for x in
                   [x0 + 2 + 9 * i for i in range(int((x1 - x0) // 9))])


def window(c, x, y, w, h):
    o = [rect(x, y, w, h, 14, c["window"], f'stroke="{c["frame"]}" stroke-width="4"')]
    o += [f'<circle cx="{x + 26 + 20 * i}" cy="{y + 24}" r="5.5" fill="{c["edge"]}"/>' for i in range(3)]
    return "".join(o)


def svg(w, h, body, label, css="", radius=20, c=LIGHT):
    style = f"<style>{css}</style>" if css else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
            f'aria-label="{label}"><title>{label}</title>{style}{rect(0, 0, w, h, radius, c["panel"])}{body}</svg>\n')
