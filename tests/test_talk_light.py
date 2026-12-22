"""The keypad's lights are brighter while somebody talks."""
import os
import time
import unittest
from unittest import mock

from natterpad import settings, talk_light
from natterpad.talk_light import TalkLight
from tests.test_lights import FakeKeypad

_NORMAL = 2


@unittest.skipIf(settings.MACOS, "not on the Mac yet")
class TalkLightTest(unittest.TestCase):
    def setUp(self):
        self.keypad = FakeKeypad(mode=1, level=_NORMAL)
        self.looks = 0  # at the talk key that still find it held
        self.light = TalkLight(self.keypad.exchange, self.listening)
        for pause in ("_POLL", "_RETRY", "_LINGER"):
            patcher = mock.patch.object(talk_light, pause, 0)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.choose()

    def listening(self):
        self.looks -= 1
        return self.looks >= 0

    def choose(self, talk="on", lights="on", level="high"):
        patcher = mock.patch.dict(os.environ, NATTERPAD_TALK_LIGHT=talk, NATTERPAD_LIGHTS=lights,
                                  NATTERPAD_LIGHT_LEVEL=level)
        patcher.start()
        self.addCleanup(patcher.stop)

    def levels(self):
        return [change[3] for change in self.keypad.changes]

    def talk(self):
        self.looks = 3
        self.light._follow()

    def test_bright_while_talking_and_normal_afterwards(self):
        self.talk()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, _NORMAL])

    def test_left_alone_unless_chosen(self):
        for choice in ({"talk": "off"}, {"lights": "keys"}, {"lights": "off"}, {"lights": "unchanged"},
                       {"level": "max"}):
            with self.subTest(choice):
                self.choose(**choice)
                self.talk()
                self.assertEqual(self.keypad.asked, 0)

    def test_a_press_that_records_nothing_changes_nothing(self):
        self.light._follow()
        self.assertEqual(self.keypad.asked, 0)

    def test_set_back_once_a_sleeping_keypad_answers_again(self):
        real = self.keypad.exchange

        def sleepy(report, read):
            self.keypad.awake = self.keypad.asked not in (2, 3)  # after it was made bright
            return real(report, read)

        self.light = TalkLight(sleepy, self.listening)
        self.talk()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, _NORMAL])
        self.assertEqual(self.keypad.asked, 6)

    def test_the_log_says_why_the_lights_did_not_get_brighter(self):
        self.keypad.awake = False
        with self.assertLogs("natterpad.talk_light", "INFO") as logs:
            self.light._brighten()
        self.assertIn("did not answer", logs.output[0])

    def test_a_level_chosen_meanwhile_is_the_one_it_returns_to(self):
        real = self.keypad.exchange

        def exchange(report, read):
            answer = real(report, read)
            self.choose(level="low")
            return answer

        self.looks = 3
        TalkLight(exchange, self.listening)._follow()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, 1])

    def test_a_keypad_that_never_confirms_is_not_changed_for_ever(self):
        real = self.keypad.exchange
        self.keypad.obeys = False
        self.keypad.level = talk_light._BRIGHT

        def silent(report, read):
            before = len(self.keypad.changes)
            answer = real(report, read)
            return answer if len(self.keypad.changes) == before else None

        self.light = TalkLight(silent, self.listening)
        self.talk()
        self.assertEqual(self.levels(), [_NORMAL] * talk_light._MOST_CHANGES)

    def test_they_stay_bright_between_phrases(self):
        phrases = iter([3, 3, 0])  # looks that find the key held, for each phrase after the first one
        waits = []

        def listening():
            held = self.listening()
            if self.looks == -1 and (more := next(phrases, None)):  # pressed again just as it was let go
                self.looks = more
                self.light.pressed()
            waits.append(held)
            return held

        self.light = TalkLight(self.keypad.exchange, listening)
        self.talk()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, _NORMAL])
        self.assertEqual(waits.count(False), 3, "all three phrases were followed")

    def test_nothing_is_changed_back_once_they_were_turned_off(self):
        real = self.keypad.exchange

        def exchange(report, read):
            answer = real(report, read)
            if self.keypad.changes:
                self.keypad.mode = 0
            return answer

        self.light = TalkLight(exchange, self.listening)
        self.talk()
        self.assertEqual(self.levels(), [talk_light._BRIGHT])

    def test_nothing_is_sent_when_they_are_bright_already(self):
        self.keypad.level = talk_light._BRIGHT
        self.talk()
        self.assertEqual(self.levels(), [_NORMAL])

    def test_without_access_it_gives_up(self):
        refused = mock.Mock(side_effect=PermissionError("no"))
        self.light = TalkLight(refused, self.listening)
        self.talk()
        self.assertEqual(refused.call_count, 2)

    def test_the_press_is_never_held_up(self):
        self.looks = 3
        slow = TalkLight(lambda *_: time.sleep(0.5), self.listening)
        slow.start()
        before = time.monotonic()
        slow.pressed()
        self.assertLess(time.monotonic() - before, 0.2)


if __name__ == "__main__":
    unittest.main()
