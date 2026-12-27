"""The page about how thoughts flow: its score, its trend and its words."""
import random
import tempfile
import unittest
from datetime import date, timedelta
from itertools import permutations
from pathlib import Path
from unittest import mock

from PIL import ImageFont

from natterpad import mind_words, stats
from natterpad.desktop import canvas, mind_image
from natterpad.desktop.canvas import Fonts
from natterpad.desktop.clicks import HEIGHT, WIDTH
from natterpad.feeling import WINDOW, feeling_in_words
from natterpad.mind import FLOW, HESITATION, PACE, VARIETY, measured_days, read
from natterpad.trend import chance, chance_with_ties, slope

_TODAY = date(2026, 12, 22)


def _counts(pace=140, flow=20, silent=20, variety=34, phrases=50):
    words = phrases * flow
    talked = 60 * words / pace
    return {"phrases": phrases, "typed": words, "said": words, "talked": talked,
            "silent": talked * silent / (100 - silent), "spans": 100, "different": 100 * variety}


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

    def test_chance_with_ties_is_close_to_shuffling(self):
        felt, values = [1, 1, 2, 2, 2, 2, 2, 3, 3, 3, 3, 2, 1, 3], [5, 3, 6, 4, 8, 9, 7, 12, 8, 13, 9, 10, 6, 7]

        def score(one):
            return abs(sum(((a > c) - (a < c)) * ((b > d) - (b < d)) for i, (a, b) in enumerate(zip(one, values))
                           for c, d in list(zip(one, values))[:i]))
        shuffler, found = random.Random(1), 0
        for _ in range(4000):
            found += score(shuffler.sample(felt, len(felt))) >= score(felt)
        self.assertAlmostEqual(chance_with_ties(felt, values), found / 4000, delta=0.01)
        self.assertEqual(chance_with_ties([2] * 14, values), 1)

    def test_one_odd_day_doesnt_change_the_slope(self):
        self.assertEqual(slope([0, 1, 2, 3, 4, 5, 6], [0, 2, 4, 90, 8, 10, 12]), 2)
        self.assertEqual(slope([1], [1]), 0)


class MindTest(unittest.TestCase):
    def test_a_usual_day_is_fifty(self):
        self.assertEqual([reading.score for reading in _readings(*[_counts()] * 5)], [50] * 5)

    def test_more_flow_scores_higher_and_longer_pauses_lower(self):
        usual = [_counts()] * 4
        for better, worse in (({"pace": 160}, {"pace": 120}), ({"flow": 26}, {"flow": 14}),
                              ({"silent": 10}, {"silent": 30}), ({"variety": 40}, {"variety": 28})):
            self.assertGreater(_readings(*usual, _counts(**better))[-1].score, 50, better)
            self.assertLess(_readings(*usual, _counts(**worse))[-1].score, 50, worse)
        wild = _readings(*usual, _counts(pace=900, flow=300, silent=1, variety=50))[-1].score
        self.assertEqual(wild, 90, "the most there is")

    def test_it_needs_three_days_with_enough_phrases(self):
        self.assertEqual(_readings(_counts(), _counts(phrases=5), _counts()), [])
        self.assertEqual(len(_readings(_counts(), None, _counts(), _counts())), 3)

    def test_days_from_before_the_new_numbers_count_for_what_they_have(self):
        old = {name: _counts()[name] for name in ("phrases", "typed")}
        newest = _readings(old, old, old, _counts(flow=25))[-1]
        self.assertEqual(set(newest.lean), {FLOW})
        self.assertEqual(set(newest.day.values), {PACE, FLOW, HESITATION, VARIETY})

    def test_a_few_more_seconds_of_silence_say_little(self):
        usual = [_counts(silent=share) for share in (3, 4, 3, 4)]
        self.assertGreater(_readings(*usual, _counts(silent=6))[-1].lean[HESITATION], -1)
        self.assertEqual(_readings(*usual, _counts(silent=12))[-1].lean[HESITATION], -2)

    def test_a_day_that_was_only_timed_at_its_end_has_no_pace_or_pauses(self):
        part = _counts(silent=1) | {"said": 90, "talked": 40, "silent": 1}
        days = _readings(part, *[_counts()] * 3)
        self.assertEqual(set(days[0].day.values), {FLOW, VARIETY})
        self.assertEqual(days[-1].usual[HESITATION], 20)

    def test_variety_is_measured_without_correction(self):
        untimed = {"said": 0, "talked": 0, "silent": 0}
        newest = _readings(*[_counts() | untimed] * 4, _counts(variety=40) | untimed)[-1]
        self.assertEqual(set(newest.lean), {FLOW, VARIETY})
        self.assertGreater(newest.score, 50)

    def test_the_words_match_the_numbers(self):
        newest = _readings(*[_counts()] * 4, _counts(flow=30, silent=35))[-1]
        said = dict(mind_words.today_in_words(newest, 3))
        self.assertEqual(said, {"You said more in one go.": "30 words in one go, against 20 usually.",
                                "You paused more.": "35% silence in sentences, against 20% usually."})
        plain = _readings(*[_counts()] * 4)[-1]
        self.assertEqual(mind_words.today_in_words(plain, 3)[0][0], "Much like your other days.")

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
        found = sum(chance(list(range(14)), [chances.random() for _ in range(14)]) <= mind_words.CHANCE
                    for _ in range(300))
        self.assertLess(found, 6, "about one in 200")

    def test_the_link_with_how_much_was_said(self):
        days = [_counts(flow=flow, phrases=5 * flow) for flow in (20, 28, 17, 25, 19, 27, 16, 26, 18, 24, 21, 22)]
        self.assertEqual(mind_words.trend_in_words(_readings(*days)),
                         ("No clear trend.", "You flow more on days when you dictate more often."))


class FeelingTest(unittest.TestCase):
    def words(self, feelings, silent):
        data = _data(*[_counts(silent=share) for share in silent])
        data["feelings"] = {day: felt for day, felt in zip(data["days"], feelings) if felt}
        return feeling_in_words(measured_days(data, _TODAY, WINDOW))

    def test_nothing_until_a_day_is_rated(self):
        self.assertIsNone(self.words([0] * 14, [20] * 14))
        self.assertEqual(self.words([0] * 13 + [2], [20] * 14),
                         ("How you felt is noted.", "After 13 more rated days, you see what goes with it."))

    def test_a_link_is_told_in_its_direction(self):
        feelings = [1, 2, 3, 2] * 5
        for step, wanted in ((-5, "Sharp days have less pausing."), (5, "Sharp days have more pausing.")):
            silent = [30 + step * felt + number % 3 for number, felt in enumerate(feelings)]
            self.assertEqual(self.words(feelings, silent)[0], wanted)

    def test_the_best_answer_that_was_given_is_named(self):
        feelings = [1, 2] * 8
        self.assertEqual(self.words(feelings, [30 - 5 * felt + number % 3 for number, felt in enumerate(feelings)])[0],
                         "Normal days have less pausing.")

    def test_somebody_who_rates_some_days_gets_there_too(self):
        self.assertEqual(self.words([2, 0, 0, 0] * 15, [20] * 60)[0], "No link with how you felt.")

    def test_no_link_is_made_up(self):
        self.assertEqual(self.words([1, 2, 3, 2] * 5, [20] * 20)[0], "No link with how you felt.")
        self.assertEqual(self.words([2] * 20, range(10, 30))[0], "No link with how you felt.")

    def test_it_is_saved_changed_and_taken_back(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "new/stats.json")
            for felt, saved in ((1, {"2026-12-22": 1}), (3, {"2026-12-22": 3}), (0, {})):
                stats.remember_feeling(felt, path, _TODAY)
                self.assertEqual(stats.load(path)["feelings"], saved)
            self.assertEqual(stats.load(path)["days"], {}, "it is no day of dictation")
            with self.assertRaises(ValueError):
                stats.remember_feeling(9, path, _TODAY)
            stats.remember_feeling(2, path, _TODAY)
            stats.remember_wpm(50, path)
            self.assertEqual(stats.load(path)["feelings"], {"2026-12-22": 2})
            for bad in ('[]', '{"2026-12-22": 9}', '{"2026-12-22": 2.0}', '{"2026-12-22": "x"}'):
                path.write_text('{"days": {}, "hours": [' + "0," * 23 + '0], "feelings": ' + bad + "}")
                with self.assertRaises(ValueError):
                    stats.load(path)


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

    def test_it_says_since_when_all_is_measured(self):
        old = {name: _counts()[name] for name in ("phrases", "typed")}
        for days, said in (((old, old, _counts(), _counts()), "all but the flow since 21 Dec"),
                           ((_counts(),) * 4, ""), ((old,) * 4, "")):
            self.assertEqual(mind_image._since(_readings(*days)), said)

    def test_impossible_figures_are_damage(self):
        for typed in (float("inf"), 1e308):
            with self.assertRaises((ValueError, ArithmeticError)):
                _readings(_counts(), _counts(), _counts() | {"said": typed})

    def test_the_answer_of_today_can_be_taken_back(self):
        data = _data(*[_counts()] * 4) | {"feelings": {_TODAY.isoformat(): 3}}
        text, actions = self.draw(data)
        self.assertIn("How does your mind feel today? Sharp.", text)
        self.assertEqual(actions, [("feel", "1"), ("feel", "2"), ("feel", "0")])

    def test_what_was_not_measured_has_no_place_on_the_ring(self):
        old = {name: _counts()[name] for name in ("phrases", "typed")}
        self.assertIn("Few pauses: not measured yet.", self.draw(_data(*[old] * 4))[0])
        self.assertIn("Few pauses: 20% silence in sentences.", self.draw(_data(old, old, old, _counts()))[0])

    def test_too_few_days(self):
        self.assertIn("1 more day ", self.draw(_data(_counts(), _counts()))[0])

    def test_the_page_says_what_it_shows(self):
        text, actions = self.draw(_data(*[_counts(flow=15 + number) for number in range(12)]))
        self.assertIn("where 50 is a usual day. Today, from 50 phrases.", text)
        self.assertIn("Rising by about", text)
        self.assertIn("It says nothing about your health.", text)
        self.assertIn("Outside the ring is more flow than usual, inside is less.", text)
        self.assertIn("Flow: 26 words in one go, outside the ring.", text)
        self.assertIn("Few pauses: 20% silence in sentences, on the ring.", text)
        self.assertEqual(actions, [("feel", "1"), ("feel", "2"), ("feel", "3")])
        self.assertIn("Monday 21 December", self.draw(_data(*[_counts()] * 4, None))[0])


if __name__ == "__main__":
    unittest.main()
