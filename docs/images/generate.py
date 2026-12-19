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

import cairosvg
from benefits import thought, time_back, whisper
from drawing import (
    BOLD, DARK, KEY_INK, LIGHT, MIC_Y, OUT, PLAIN, SPOKEN, TITLE, TYPED, bars, dots, draw_toad, keypad, load_fonts,
    rect, svg, text, width, window,
)

if len(sys.argv) != 2:
    sys.exit("usage: uv run docs/images/generate.py path/to/fonts")

load_fonts(sys.argv[1])
PLATFORMS = "Linux, Windows and Mac"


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
    for name, make in (("hero", hero), ("demo", demo), ("keypad", diagram),
                       ("time-back", time_back), ("whisper", whisper), ("thought", thought)):
        (OUT / f"{name}-{theme}.svg").write_text(make(colours), encoding="utf-8")
(OUT / "demo-still.svg").write_text(demo(DARK, still=True), encoding="utf-8")
cairosvg.svg2png(social(DARK).encode(), write_to=str(OUT / "social-preview.png"))
