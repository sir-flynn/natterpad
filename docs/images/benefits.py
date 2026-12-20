"""The README pictures of what dictation gives you. Used by generate.py.

The figures are one person's first two days with Natterpad, 19 and 20 December 2026, and everything that stands
for a figure is drawn to scale.
"""
from drawing import (
    BOLD, KEY_INK, PLAIN, SPOKEN, TITLE, TYPED, bars, draw_toad, keypad, rect, svg, text, width, window,
)

WORDS = 8069
TYPING_MINUTES = 121 + 14 / 60  # at their own typing speed
TALKING_MINUTES = 56 + 32 / 60  # holding the mic key, pauses included
TYPING_WPM, TALKING_WPM = 68, 143
LEFT, RIGHT = 40, 790


def _lines(c, y, *lines):
    for line in lines:
        assert LEFT + width(line, 28, PLAIN) <= RIGHT, line
    return "".join(text(LEFT, y + 36 * i, line, 28, PLAIN, c["ink"]) for i, line in enumerate(lines))


def _outlined(c, x, y, w, h, r, fill):
    return rect(x, y, w, h, r, fill, f'stroke="{c["ink"]}" stroke-width="3"')


def _mug(c, x, y):
    return (f'<g transform="translate({x} {y})" fill="none" stroke="{c["ink"]}" stroke-width="5" '
            f'stroke-linecap="round" stroke-linejoin="round">'
            f'<path d="M44 34h9a11 11 0 0 1 0 24h-9"/><path d="M0 26h44v28a14 14 0 0 1-14 14H14A14 14 0 0 1 0 54z" '
            f'fill="{c["cap"]}"/><path d="M13 14c-6-7 6-9 0-16M31 14c-6-7 6-9 0-16"/></g>')


def time_back(c):
    minute = (RIGHT - LEFT) / TYPING_MINUTES
    talked = TALKING_MINUTES * minute
    gap = LEFT + talked
    b = [text(LEFT, 72, "65 minutes back in two days", 50, TITLE, c["ink"]),
         text(LEFT, 130, "Typing it: 2 h 1 min 14 s", 30, BOLD, c["ink"]),
         _outlined(c, LEFT, 146, RIGHT - LEFT, 50, 8, c["cap"]),
         text(LEFT, 250, "Saying it: 56 min 32 s", 30, BOLD, c["ink"]),
         _outlined(c, LEFT, 266, talked, 72, 8, c["held"]),
         bars(LEFT + 10, gap - 8, 302, 3, 40, KEY_INK),
         f'<rect x="{gap + 6:.1f}" y="222" width="{RIGHT - gap - 6:.1f}" height="116" rx="8" fill="none" '
         f'stroke="{c["ink"]}" stroke-width="3" stroke-dasharray="9 8"/>',
         draw_toad(c, gap + 16, 238, 92, resting=True), _mug(c, gap + 122, 254),
         text(gap + 206, 272, "65 min,", 30, BOLD, c["ink"]), text(gap + 206, 310, "yours again", 30, BOLD, c["ink"]),
         _lines(c, 388, f"One person's first two days: {WORDS:,} words, against",
                f"typing them at their own {TYPING_WPM} words a minute.")]
    return svg(830, 452, "".join(b), "65 minutes back in two days: 56 min 32 s to say what takes 2 h 1 min 14 s to type", c=c)


def whisper(c):
    floor = 330
    b = [text(LEFT, 78, "Someone asleep? Just whisper.", 48, TITLE, c["ink"]),
         draw_toad(c, LEFT, 170, 140)]
    # a whisper: a few small strokes between the mouth and the keypad
    b.append("".join(rect(190 + 11 * i, 246 - h / 2, 5, h, 2.5, c["ink"]) for i, h in enumerate((8, 14, 8))))
    b.append(keypad(c, 232, 136, 0.42))
    b.append(window(c, 310, 178, 284, 116))
    b.append(text(334, 258, "Home by six", 36, TYPED, c["ink"]))
    b.append(draw_toad(c, 650, 196, 120, resting=True))
    for x, y, size in ((736, 196, 30), (762, 170, 40)):
        b.append(text(x, y, "z", size, SPOKEN, c["ink"]))
    b.append(f'<path d="M626 {floor}v-34q84-34 168 0v34z" fill="{c["body"]}" stroke="{c["ink"]}" stroke-width="3" '
             f'stroke-linejoin="round"/>')
    b.append(_lines(c, 378, "Hold the mic key, with the keypad 3 to 5 cm from", "your mouth, and whisper."))
    return svg(830, 442, "".join(b), "Someone asleep? Just whisper, with the keypad 3 to 5 cm from your mouth", c=c)


def thought(c):
    spoken, typed = TALKING_WPM / 6, TYPING_WPM / 6  # words in ten seconds
    pitch = (RIGHT - LEFT) / spoken
    b = [text(LEFT, 78, "Say it before it slips away", 50, TITLE, c["ink"]), draw_toad(c, 690, 22, 100)]

    def row(y, label, count, fill):
        b.append(text(LEFT, y, label, 30, BOLD, c["ink"]))
        for i in range(int(count) + 1):
            part = min(1, count - i)
            if part > 0.02:
                b.append(_outlined(c, LEFT + i * pitch, y + 16, (pitch - 8) * part, 44, 5, fill))

    row(148, "Ten seconds of talking: about 24 words", spoken, c["held"])
    row(252, "Ten seconds of typing: about 11 words", typed, c["cap"])
    b.append(_lines(c, 364, "One person's averages on their first two days:",
                    f"{TALKING_WPM} words a minute spoken, {TYPING_WPM} typed."))
    return svg(830, 428, "".join(b), "Say it before it slips away: ten seconds is about 24 words spoken or about 11 typed", c=c)
