"""The rule that tells the talk key on the keyboard from everything else, with times as they were measured on GNOME."""
import sys
import unittest

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux.talk_key_tally import Tally

_HOLD = (1.0, 1.5, 1.53, 1.56, 1.59, 1.7)  # the press, some repeats and the release


class TallyTest(unittest.TestCase):
    def last_other(self, activities=(), signals=(), now=None):
        """Watched from 0.1, after a key of our own at 0.05. The desktop tells of each a little later."""
        tally = Tally(0.1)
        tally.place(0.102)
        tally.start_from(0.05)
        news = [(at, 1, tally.activity, at) for at in activities] + \
               [(at + late, 0, tally.signal, int(1000 * at) / 1000) for at, late in signals]
        for _, _, tell, at in sorted(news, key=lambda one: one[:2]):
            tell(at)
        return tally.last_other(now or max(activities, default=0.05))

    def signals(self, times=_HOLD, late=0.001):
        return [(at, late) for at in times]

    def test_only_the_talk_key(self):
        self.assertEqual(self.last_other(), 0.05)
        for later in (0.0, 0.0003, 0.002, 0.027):
            for late in (0.0, 0.001, 0.01):  # so the signal can also come first
                with self.subTest(later=later, late=late):
                    self.assertEqual(self.last_other([at + later for at in _HOLD], self.signals(late=late)), 0.05)

    def test_an_enter_or_a_click(self):
        for pressed in (0.2, 0.9, 0.94, 0.97, 0.999, 1.001, 1.01, 1.3, 1.49, 1.55, 1.69, 1.701, 1.71, 2.5):
            for held in (0.005, 0.06):
                with self.subTest(pressed=pressed, held=held):
                    used = sorted([*_HOLD, pressed, pressed + held])
                    self.assertIsNone(self.last_other(used, self.signals()))

    def test_two_keys_that_the_desktop_took_for_one(self):
        """GNOME hung from before an Enter until after the talk key was pressed."""
        self.assertIsNone(self.last_other([1.1, 1.7], self.signals((1.0, 1.7))))

    def test_two_repeats_that_the_desktop_took_for_one(self):
        self.assertEqual(self.last_other([1.0, 1.5, 1.561, 1.59, 1.7], self.signals()), 0.05)
        for pressed in (1.51, 1.545, 1.6):
            with self.subTest(pressed):
                used = sorted([1.0, 1.5, 1.561, 1.59, 1.7, pressed, pressed + 0.06])
                self.assertIsNone(self.last_other(used, self.signals()), "one repeat too many explains no other key")

    def test_the_release_right_after_a_repeat(self):
        """GNOME isn't watched for a moment then."""
        self.assertEqual(self.last_other(_HOLD[:-1], self.signals((*_HOLD[:-1], 1.595))), 0.05)

    def test_a_signal_or_an_activity_too_many(self):
        self.assertIsNone(self.last_other(_HOLD[1:], self.signals()))
        self.assertIsNone(self.last_other(_HOLD[:-1], self.signals()))
        self.assertIsNone(self.last_other(_HOLD, self.signals(_HOLD[:-1])))
        self.assertIsNone(self.last_other(_HOLD, self.signals((1.0, 1.7))), "a desktop that doesn't tell of repeats")
        self.assertIsNone(self.last_other(_HOLD, [(0.0, 0.0)] * 6), "or that sends no times")

    def test_an_activity_that_the_watch_missed(self):
        self.assertIsNone(self.last_other(_HOLD, self.signals(), now=1.8))
        self.assertIsNone(self.last_other(now=0.5))

    def test_the_talk_key_while_the_watch_begins(self):
        for pressed, known in ((0.09, True), (0.1, False), (0.1015, False), (0.103, True)):
            with self.subTest(pressed):
                tally = Tally(0.1)
                if pressed > 0.102:
                    tally.place(0.102)
                tally.signal(pressed)
                tally.place(0.102)
                tally.start_from(0.05)
                if pressed > 0.102:
                    tally.activity(pressed + 0.001)
                self.assertEqual(tally.last_other(0.05) is not None, known)

    def test_nothing_is_certain_before_the_watch_has_begun(self):
        self.assertIsNone(Tally(0.1).last_other(0.05))

    def test_it_ends_at_the_first_movement_of_the_mouse(self):
        tally = Tally(0.1)
        tally.place(0.102)
        for number in range(5):
            tally.activity(1 + number * 0.008)
        self.assertTrue(tally.broken)


if __name__ == "__main__":
    unittest.main()
