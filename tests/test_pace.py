"""How fast somebody is talking right now."""
import unittest
from datetime import date, datetime
from unittest import mock

from PIL import ImageFont

from natterpad.desktop import canvas
from natterpad.desktop.stats_image import draw_stats
from natterpad.desktop.stats_tips import draw_tips
from natterpad.pace import SHOWN, Pace, PaceMeter, against_keyboard, against_usual
from natterpad.stats import add, empty, phrase_counts

_USUAL = 100.0


class PaceTest(unittest.TestCase):
    def test_there_is_none_in_the_first_two_seconds(self):
        meter = PaceMeter()
        meter.note(4, 2.4, 1.8)
        self.assertIsNone(meter.read())
        meter.note(4, 2.5, 1.8)
        self.assertEqual(meter.read().seconds, 2)

    def test_words_that_arrive_together_are_spread_over_the_time_they_took(self):
        meter = PaceMeter()
        meter.note(8, 4.5, 4.0)
        self.assertEqual(meter.read(), Pace(7, 4, [1, 2, 2, 2]))  # the eighth ended as the fifth second began

    def test_words_after_a_pause_are_not_put_into_it(self):
        meter = PaceMeter()
        meter.note(2, 1.5, 0.9)
        meter.note(4, 9.5, 8.9)
        self.assertEqual(meter.read().each, [2, 0, 0, 0, 0, 0, 0, 0, 2])

    def test_a_cancelled_word_is_not_counted_twice(self):
        meter = PaceMeter()
        for words, end in ((3, 1.5), (2, 1.5), (3, 2.5)):
            meter.note(words, end + 0.5, end)
        meter.note(3, 4.5, 2.5)
        self.assertEqual(meter.read().words, 4)

    def test_steady_talking_is_level_and_a_pause_brings_it_down(self):
        meter = PaceMeter()
        for second in range(1, 61):
            meter.note(2 * second, second + 0.5, second - 0.01)
        pace = meter.read()
        self.assertEqual(set(pace.columns()), {120})
        self.assertEqual(len(pace.columns()), SHOWN)
        self.assertEqual(against_keyboard(pace, 40), "Your keyboard would be 80 words behind")
        meter.note(120, 65.5, 59.99)
        self.assertEqual(meter.read().columns()[-1], 0)
        self.assertEqual(against_usual(meter.read(), _USUAL), "A pause to think")

    def test_what_is_said_of_it(self):
        self.assertEqual(against_keyboard(Pace(5, 6, [0]), 40), "Your keyboard would be 1 word behind")
        self.assertEqual(against_keyboard(Pace(2, 6, [0]), 40), "Your keyboard would be keeping up")
        for each, said in ((2, "20% faster than your usual 100 wpm"), (1, "40% slower than your usual 100 wpm")):
            self.assertEqual(against_usual(Pace(0, 5, [each] * 5), _USUAL), said)
        self.assertEqual(against_usual(Pace(0, 5, [2, 2, 1, 2, 1]), _USUAL), "Your usual pace is 100 wpm")

    def test_the_first_phrase_is_not_compared_with_itself(self):
        self.assertIn("first phrase", against_usual(Pace(6, 3, [2, 2, 2]), 0))

    def test_it_takes_the_place_of_the_week(self):
        data, today = empty(), date(2026, 12, 19)
        add(phrase_counts("word " * 50, 20.0), data, datetime(2026, 12, 19, 14))
        with mock.patch.object(canvas.Canvas, "_font", lambda _self, size, _bold: ImageFont.load_default(size)):
            week, details = draw_stats(data, today, None, 1.0), len(draw_tips(data, today, None, 1.0))
            for each in ([0, 0], [3] * 34, [40] * 5):
                data.update(usual=100.0, pace=Pace(sum(each), len(each), each))
                self.assertNotEqual(draw_stats(data, today, None, 1.0).tobytes(), week.tobytes())
            self.assertEqual((details, len(draw_tips(data, today, None, 1.0))), (33, 2))


if __name__ == "__main__":
    unittest.main()
