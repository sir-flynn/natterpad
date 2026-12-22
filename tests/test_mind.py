"""The page about how thoughts flow: its score, its trend and its words."""
import random
import unittest
from datetime import date, timedelta
from itertools import permutations
from unittest import mock

from PIL import ImageFont

from natterpad import mind_words
from natterpad.desktop import canvas, mind_image
from natterpad.desktop.canvas import Fonts
from natterpad.desktop.clicks import HEIGHT, WIDTH
from natterpad.mind import FLOW, PACE, PAUSES, VARIETY, measured_days, read
from natterpad.trend import chance, slope

_TODAY = date(2026, 12, 22)


def _counts(pace=140, flow=20, pause=8, variety=34, phrases=50):
    words = phrases * flow
    return {"phrases": phrases, "typed": words, "seconds": 60 * words / pace, "gaps": 40, "gap_seconds": 40 * pause,
            "spans": 100, "different": 100 * variety}


def _data(*days):
    return {"days": {(_TODAY - timedelta(days=len(days) - 1 - number)).isoformat(): counts
                     for number, counts in enumerate(days) if counts}}


def _readings(*days):
    return read(measured_days(_data(*days), _TODAY))


class TrendTest(unittest.TestCase):
    def test_chance_is_exact(self):
        def score(values):
            return abs(sum((b > a) - (b < a) for place, b in enumerate(values)
                           for a in values[:place]))
        values = [0, 1, 3, 2, 4, 5]
        orders = list(permutations(values))
        self.assertAlmostEqual(chance(list(range(6)), values),
                               sum(score(order) >= score(values) for order in orders) / len(orders))
        self.assertEqual(chance([1], [1]), 1)
        self.assertEqual(chance([1, 2, 3], [5, 5, 5]), 1)

    def test_one_odd_day_doesnt_change_the_slope(self):
        self.assertEqual(slope([0, 1, 2, 3, 4, 5, 6], [0, 2, 4, 90, 8, 10, 12]), 2)
        self.assertEqual(slope([1], [1]), 0)


class MindTest(unittest.TestCase):
    def test_a_usual_day_is_fifty(self):
        self.assertEqual([reading.score for reading in _readings(*[_counts()] * 5)], [50] * 5)

    def test_more_flow_scores_higher_and_longer_pauses_lower(self):
        usual = [_counts()] * 4
        for better, worse in (({"pace": 160}, {"pace": 120}), ({"flow": 26}, {"flow": 14}),
                              ({"pause": 5}, {"pause": 12}), ({"variety": 40}, {"variety": 28})):
            self.assertGreater(_readings(*usual, _counts(**better))[-1].score, 50, better)
            self.assertLess(_readings(*usual, _counts(**worse))[-1].score, 50, worse)
        wild = _readings(*usual, _counts(pace=900, flow=300, pause=0.1, variety=50))[-1].score
        self.assertEqual(wild, 90, "the most there is")

    def test_it_needs_three_days_with_enough_phrases(self):
        self.assertEqual(_readings(_counts(), _counts(phrases=5), _counts()), [])
        self.assertEqual(len(_readings(_counts(), None, _counts(), _counts())), 3)

    def test_days_from_before_the_new_numbers_count_for_what_they_have(self):
        old = {name: _counts()[name] for name in ("phrases", "typed", "seconds")}
        newest = _readings(old, old, old, _counts(pace=170))[-1]
        self.assertEqual(set(newest.lean), {PACE, FLOW})
        self.assertEqual(set(newest.day.values), {PACE, FLOW, PAUSES, VARIETY})

    def test_the_words_match_the_numbers(self):
        said = dict(mind_words.today_in_words(_readings(*[_counts()] * 4, _counts(flow=30, pause=14))[-1]))
        self.assertEqual(said, {"You said more in one go.": "30 words in one go, against 20 usually.",
                                "You left longer pauses.": "14.0 s between phrases, against 8.0 usually."})
        self.assertEqual(mind_words.today_in_words(_readings(*[_counts()] * 4)[-1])[0][0], "Much like your other days.")

    def test_a_trend_and_what_is_behind_it(self):
        rising = [_counts(flow=15 + number) for number in range(12)]
        self.assertRegex(" ".join(mind_words.trend_in_words(_readings(*rising))),
                         r"^Rising by about \d+ points a week\. Most of all from longer phrases\.$")
        self.assertRegex(" ".join(mind_words.trend_in_words(_readings(*rising[::-1]))),
                         r"^Falling by about \d+ points a week\. Most of all from shorter phrases\.$")

    def test_no_trend_is_made_up(self):
        self.assertEqual(mind_words.trend_in_words(_readings(*[_counts()] * 5)),
                         ("Too early for a trend.", "It takes 2 more days of dictation."))
        self.assertEqual(mind_words.trend_in_words(_readings(*[_counts()] * 9))[0], "No clear trend.")
        chances = random.Random(1)
        found = sum(chance(list(range(14)), [chances.random() for _ in range(14)]) <= mind_words._CHANCE
                    for _ in range(300))
        self.assertLess(found, 6, "about one in 200")

    def test_the_link_with_how_much_was_said(self):
        days = [_counts(flow=flow, phrases=5 * flow) for flow in (20, 28, 17, 25, 19, 27, 16, 26, 18, 24, 21, 22)]
        self.assertEqual(mind_words.trend_in_words(_readings(*days)),
                         ("No clear trend.", "You flow more on days when you dictate more often."))


class MindImageTest(unittest.TestCase):
    def draw(self, data, on=("mind", "stats"), problem=""):
        with mock.patch.object(mind_image, "is_on", on.__contains__), \
                mock.patch.object(mind_image, "overridden", return_value=False), \
                mock.patch.object(canvas, "ImageFont") as fonts:
            fonts.truetype.side_effect = lambda _file, size, **_: ImageFont.load_default(size)
            picture, text, clicks = mind_image.draw_mind(data, _TODAY, Fonts(("", 0), ("", 0)), 1.0, problem)
        self.assertEqual(picture.size, (WIDTH, HEIGHT))
        return text, [click.action for click in clicks]

    def test_it_asks_before_it_measures(self):
        text, actions = self.draw(_data(), on=("stats",))
        self.assertIn("off until you turn it on", text)
        self.assertEqual(actions, [("set", "mind", "on")])
        self.assertEqual(self.draw(_data(), on=())[1], [], "nothing to turn on while words aren't counted")

    def test_it_says_since_when_there_are_pauses(self):
        old = {name: _counts()[name] for name in ("phrases", "typed", "seconds")}
        for days, said in (((old, old, _counts(), _counts()), "pauses and variety since 21 Dec"),
                           ((_counts(),) * 4, ""), ((old,) * 4, "")):
            self.assertEqual(mind_image._since(_readings(*days)), said)

    def test_impossible_figures_are_damage(self):
        for typed in (float("inf"), 1e308):
            with self.assertRaises((ValueError, ArithmeticError)):
                _readings(_counts(), _counts(), _counts() | {"typed": typed})

    def test_too_few_days(self):
        self.assertIn("1 more day ", self.draw(_data(_counts(), _counts()))[0])

    def test_the_page_says_what_it_shows(self):
        text, actions = self.draw(_data(*[_counts(flow=15 + number) for number in range(12)]))
        self.assertIn("where 50 is a usual day. Today, from 50 phrases.", text)
        self.assertIn("Rising by about", text)
        self.assertIn("It says nothing about your health.", text)
        self.assertEqual(actions, [])
        self.assertIn("Monday 21 December", self.draw(_data(*[_counts()] * 4, None))[0])


if __name__ == "__main__":
    unittest.main()
