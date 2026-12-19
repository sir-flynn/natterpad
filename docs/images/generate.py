# /// script
# requires-python = ">=3.10"
# dependencies = ["uharfbuzz==0.57.0", "fonttools==4.69.1", "cairosvg==2.9.1"]
# ///
"""Builds the README artwork and social preview in this folder.

Run with uv, which installs the packages listed above, and name a folder that holds the fonts:

    uv run docs/images/generate.py path/to/fonts

The fonts use the SIL Open Font License and are not kept in this repo. Download each variable font from
https://github.com/google/fonts/tree/main/ofl and rename it as shown:

    grandstander/Grandstander[wght].ttf                      Grandstander.ttf
    nunitosans/NunitoSans[YTLC,opsz,wdth,wght].ttf           NunitoSans.ttf
    recursive/Recursive[CASL,CRSV,MONO,slnt,wght].ttf        Recursive.ttf

Text is shaped with HarfBuzz and written as paths, so readers do not need the fonts. Rendering the
social preview needs the Cairo library. To name another platform, change PLATFORMS. The toad and the
colours come from the app itself.
"""
import math
import sys
from pathlib import Path

import cairosvg
import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[1]))  # for the app's own artwork

from natterpad.desktop.artwork import Curve, toad  # noqa: E402
from natterpad.palette import LEAF, POND, STRIPE, THROAT, TOAD  # noqa: E402

if len(sys.argv) != 2:
    sys.exit("usage: uv run docs/images/generate.py path/to/fonts")

PLATFORMS = "Linux, Windows and Mac"
FACES = {name: hb.Face(hb.Blob.from_file_path(Path(sys.argv[1], f"{name}.ttf")))
         for name in ("Grandstander", "NunitoSans", "Recursive")}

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
fonts = {}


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
def draw_toad(c, x, y, size):
    parts = []
    for shape in toad(c["skin"]):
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


# ---------- hero and social card ----------
def hero(c):
    kx, ky = 40, 30
    cy = ky + MIC_Y
    tx = 204
    b = [text(tx, 102, "Natterpad", 86, TITLE, c["ink"]),
         text(tx + 3, 152, "Dictation", 42, BOLD, c["ink"])]
    wx, wy, ww, wh = 300, 184, 490, 172
    # the ribbon runs from the held key into the window
    b.append(rect(130, cy + 4, wx - 130, 56, 0, c["held"]))
    b.append(bars(172, wx - 6, cy + 32, 3, 38, KEY_INK))
    b.append(keypad(c, kx, ky))
    b.append(draw_toad(c, 648, 44, 152))
    b.append(window(c, wx, wy, ww, wh))
    fx = wx + 28
    b.append(text(fx, wy + 88, "Words appear here", 34, TYPED, c["ink"]))
    b.append(text(fx, wy + 136, "as you speak", 34, TYPED, c["ink"]))
    b.append(rect(fx + width("as you speak", 34, TYPED) + 4, wy + 106, 5, 40, 1, c["caret"]))
    b.append(text(tx + 3, 416, "Hold the mic key and talk. Your words are", 28, PLAIN, c["ink"]))
    b.append(text(tx + 3, 454, "typed as you speak. It works offline.", 28, PLAIN, c["ink"]))
    return svg(830, 520, "".join(b), "Natterpad: hold the mic key and your words are typed as you speak", c=c)


def social(c):
    s = 1.16
    kx, ky = 84, 53
    cy = ky + MIC_Y * s
    tx = 300
    b = [text(tx, 168, "Natterpad", 128, TITLE, c["ink"]),
         text(tx + 5, 236, "Dictation", 62, BOLD, c["ink"])]
    wx, wy, ww, wh = 440, 278, 756, 168
    b.append(rect(200, cy + 8, wx - 200, 66, 0, c["held"]))
    b.append(bars(248, wx - 8, cy + 41, 3, 46, KEY_INK))
    b.append(keypad(c, kx, ky, s))
    b.append(draw_toad(c, 966, 54, 250))
    b.append(window(c, wx, wy, ww, wh))
    fx = wx + 34
    line = "Words appear as you speak"
    b.append(text(fx, wy + 108, line, 44, TYPED, c["ink"]))
    b.append(rect(fx + width(line, 44, TYPED) + 6, wy + 69, 6, 52, 1, c["caret"]))
    for y, line in ((518, f"Offline typing for {PLATFORMS}."), (570, "Push-to-talk with the Ulanzi Vibe Key AU05.")):
        right = tx + 5 + width(line, 40, PLAIN)
        assert right <= wx + ww, f"{line!r} ends at {right:.0f}, past the window edge at {wx + ww}"
        b.append(text(tx + 5, y, line, 40, PLAIN, c["ink"]))
    return svg(1280, 640, "".join(b), "Natterpad", radius=0, c=c)


# ---------- diagram ----------
def diagram(c):
    s, kx, ky = 1.2, 48, 34
    b = [keypad(c, kx, ky, s, held=True, notch=False)]
    cx, knob = kx + 62 * s, ky + 100 * s
    # one arc with an arrowhead at each end: the knob turns both ways
    r, turn = 35, math.radians(112)
    ex, ey = r * math.sin(turn), -r * math.cos(turn)
    heads = ""
    for side in (1, -1):
        for spread in (math.radians(215), math.radians(130)):
            way = turn + spread
            heads += f"M{side * ex:.1f} {ey:.1f}l{side * 16 * math.cos(way):.1f} {16 * math.sin(way):.1f}"
    b.append(f'<g transform="translate({cx:.1f} {knob + 6:.1f})" fill="none" stroke="{KEY_INK}" stroke-width="5" '
             f'stroke-linecap="round" stroke-linejoin="round">'
             f'<path d="M{-ex:.1f} {ey:.1f}A{r} {r} 0 1 1 {ex:.1f} {ey:.1f}{heads}"/></g>')
    rows = [(knob, "Knob", ["Turn to move the cursor left or right.", "Press for Backspace."], kx + 110 * s),
            (ky + 216 * s, "Mic", ["Hold to dictate. Let go to finish."], kx + 104 * s),
            (ky + 306 * s, "Confirm", ["Presses Enter."], kx + 104 * s),
            (ky + 396 * s, "Cancel", ["Deletes the previous word."], kx + 104 * s)]
    tx = 268
    for y, name, lines, start in rows:
        b.append(f'<path d="M{start+8:.1f} {y:.1f}H{tx-20}" stroke="{c["ink"]}" stroke-width="3"/>'
                 f'<circle cx="{start+8:.1f}" cy="{y:.1f}" r="5" fill="{c["ink"]}"/>')
        top = y + (-10 if len(lines) == 1 else -26)
        b.append(text(tx, top + 4, name, 36, BOLD, c["ink"]))
        for i, line in enumerate(lines):
            b.append(text(tx, top + 42 + i * 36, line, 28, PLAIN, c["ink"]))
    return svg(830, 620, "".join(b), "Labelled keypad: knob, mic, confirm and cancel", c=c)


# ---------- demo ----------
T = 14.0
RELEASE = 6.6


class Anim:
    """Step animations. Without motion every element rests in its final state."""

    def __init__(self):
        self.rules, self.frames, self.n = [], [], 0

    def visible(self, spans, rest):
        """Class for an element shown only during spans. rest: shown in the still picture?"""
        self.n += 1
        name = f"a{self.n}"
        stops, shown = [], any(a <= 0 for a, _ in spans)
        stops.append((0, shown))
        for a, b in spans:
            if a > 0:
                stops.append((a, True))
            if b < T:
                stops.append((b, False))
        self._add(name, "".join(f"{t / T * 100:.2f}%{{opacity:{int(v)}}}" for t, v in stops)
                  + f"to{{opacity:{int(stops[-1][1])}}}", "step-end")
        return f'class="{name}"' + ("" if rest else ' opacity="0"')

    def keys(self, stops, timing="linear"):
        self.n += 1
        name = f"a{self.n}"
        self._add(name, "".join(f"{t / T * 100:.2f}%{{{v}}}" for t, v in stops), timing)
        return f'class="{name}"'

    def _add(self, name, frames, timing):
        self.frames.append(f"@keyframes {name}{{{frames}}}")
        self.rules.append(f".{name}{{animation:{name} {T:g}s {timing} infinite}}")

    def css(self):
        return "".join(self.frames) + "@media (prefers-reduced-motion:no-preference){" + "".join(self.rules) + "}"


def demo(c, still=False):
    a = Anim()
    kx, ky, press = 40, 30, 0.9
    cy = ky + MIC_Y
    end = T - 0.35
    b = []
    tx = 204
    # what is happening now
    def say(lines, spans, rest=False):
        return f"<g {a.visible(spans, rest)}>" + "".join(
            text(tx, 72 + 42 * i, ln, 34, BOLD, c["ink"]) for i, ln in enumerate(lines)) + "</g>"
    b.append(say(["Hold the mic key and talk.", "Words are typed as you speak."], [(0, 3.75), (end, T)]))
    b.append(say(["Hold the mic key and talk.", "\u201cUm\u201d is left out."], [(3.75, RELEASE)]))
    b.append(say(["Let go of the key. Only the", "changed ending is retyped."], [(RELEASE, end)], True))

    # spoken words over the held-key ribbon: (word, start, end)
    spoken = [("Move", 1.2, 1.55), ("lunch", 1.6, 2.05), ("to", 2.1, 2.35), ("um", 2.55, 3.0),
              ("Friday", 3.2, 3.8), (None, 3.8, 4.5), ("then", 4.5, 4.8), ("tell", 4.85, 5.15), ("Sam", 5.2, 5.7)]
    x = tx + 4
    ribbon_y, rh = cy - 24, 60
    mid = ribbon_y + rh / 2
    place, voice, grow = [], [], [(press, 128.0)]
    for i, (w, t0, t1) in enumerate(spoken):
        ww = width(w, 28, SPOKEN) if w else 29
        place.append((w, x, ww, t0, t1))
        grow += [(t0, x - 2), (t1, x + ww + 4)]
        mark = dots(x, x + ww, mid, KEY_INK) if w is None else bars(x, x + ww, mid, i + 2, 40, KEY_INK)
        voice.append(f"<g {a.visible([(t1 - .05, end)], True)}>{mark}</g>")
        x += ww + (0 if w is None or spoken[min(i + 1, 8)][0] is None else 10)
    full = x + 8
    assert full <= 800, full
    grow.append((RELEASE, full))
    k = lambda v: f"transform:scaleX({(v - 120) / (full - 120):.4f})"
    stops = [(0, k(120)), (press, k(120))] + [(t, k(v)) for t, v in grow[1:]] + [(end, k(full)), (end + .01, k(120)), (T, k(120))]
    cls = a.keys(stops)
    b.append(f'<g transform="translate(120 {ribbon_y:.1f})"><rect {cls} width="{full - 120:.1f}" height="{rh}" fill="{c["held"]}"/></g>')
    b += voice
    for w, wx, ww, t0, t1 in place:
        if w is None:
            continue
        colour = c["soft"] if w == "um" else c["ink"]
        b.append(text(wx, ribbon_y - 18, w, 28, SPOKEN, colour, a.visible([(t0, end)], True)))
        if w == "um":
            b.append(f'<path {a.visible([(3.75, end)], True)} d="M{wx-4:.1f} {ribbon_y-27:.1f}h{ww+8:.1f}" stroke="{c["ink"]}" stroke-width="4" stroke-linecap="round"/>')
    b.append(keypad(c, kx, ky, held=True, mic_class=a.visible([(press, RELEASE)], False)))

    # the focused window
    wx, wy, ww, wh = tx, 324, 586, 166
    b.append(window(c, wx, wy, ww, wh))
    fs, fx, l1, l2 = 36, wx + 28, wy + 86, wy + 136
    adv = width("M", fs, TYPED)
    caret = [(0.0, 0, 0)]
    live = [("Move", 2.15), (" lunch", 2.65), (" to", 2.95), (" Friday", 4.4), (" then", 5.4), (" tell", 5.75), (" Sam", 6.95)]
    tail_at, gap = 8.1, 0.06          # when the review starts to retype, and seconds per key
    tail = " then tell Sam"
    col, line, cells = 0, 0, []
    for word, t in live:
        for j, ch in enumerate(word):
            at = t + j * 0.03
            if word == " then" and j == 0:
                cells.append([" ", 0, col, at]); caret.append((at, col + 1, 0)); col, line = 0, 1
                continue
            cells.append([ch, line, col, at]); col += 1
            caret.append((at, col, line))
    t = tail_at
    for cell in reversed(cells[-len(tail):]):
        cell.append(t)
        # deleting the space before "then" puts the caret back after "Friday"
        caret.append((t, cell[2], cell[1])); t += gap
    t += 0.25
    fresh, col, line = [], len("Move lunch to Friday"), 0
    for ch in ", then tell Sam. ":
        if ch == " " and line == 0:
            caret.append((t, col + 1, 0)); line, col = 1, 0
        else:
            fresh.append((ch, line, col, t)); col += 1
            caret.append((t, col, line))
        t += gap
    done = t
    ys = (l1, l2)
    n2 = len("then tell Sam")
    # tint: the ending about to change, then the ending that replaced it
    x1 = fx + 20 * adv
    old = a.visible([(tail_at - .75, tail_at + gap)], False)
    b.append(f"<g {old}>{rect(fx - 4, l2 - 34, n2 * adv + 8, 46, 6, c['mark'])}</g>")
    new = a.visible([(done, end)], True)
    b.append(f"<g {new}>{rect(x1, l1 - 34, adv + 2, 46, 6, c['mark'])}{rect(fx - 4, l2 - 34, (n2 + 1) * adv + 8, 46, 6, c['mark'])}</g>")
    for cell in cells:
        if cell[0] == " ":
            continue
        ch, ln, co, at = cell[:4]
        kept = len(cell) == 4
        b.append(text(fx + co * adv, ys[ln], ch, fs, TYPED, c["ink"], a.visible([(at, end if kept else cell[4])], kept)))
    for ch, ln, co, at in fresh:
        if ch != " ":
            b.append(text(fx + co * adv, ys[ln], ch, fs, TYPED, c["ink"], a.visible([(at, end)], True)))
    caret.append((end, 0, 0))
    pos = lambda co, ln: f"transform:translate({co * adv + 3:.1f}px,{ln * (l2 - l1)}px)"
    cls = a.keys([(t, pos(co, ln)) for t, co, ln in caret] + [(T, pos(0, 0))], "step-end")
    rest = f"transform:translate({(n2 + 2) * adv + 3:.1f}px,{l2 - l1}px)"
    b.append(f'<g transform="translate({fx:.1f} {l1 - 34:.1f})"><rect {cls} style="{rest}" width="5" height="44" rx="1" fill="{c["caret"]}"/></g>')
    label = "Illustration: words appear while the mic key is held, um is left out, and the ending is corrected on release"
    return svg(830, 520, "".join(b), label, "" if still else a.css(), c=c)


for theme, colours in (("light", LIGHT), ("dark", DARK)):
    for name, make in (("hero", hero), ("demo", demo), ("keypad", diagram)):
        (OUT / f"{name}-{theme}.svg").write_text(make(colours), encoding="utf-8")
(OUT / "demo-still.svg").write_text(demo(DARK, still=True), encoding="utf-8")
cairosvg.svg2png(social(DARK).encode(), write_to=str(OUT / "social-preview.png"))
