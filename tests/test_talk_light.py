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
        for patcher in (mock.patch.object(talk_light, "_POLL", 0), mock.patch.object(talk_light, "_RETRY", 0)):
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
        for choice in ({"talk": "off"}, {"lights": "keys"}, {"lights": "off"}, {"lights": "unchanged"}):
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
            self.keypad.awake = self.keypad.asked not in (1, 2)
            return real(report, read)

        self.light = TalkLight(sleepy, self.listening)
        self.talk()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, _NORMAL])
        self.assertEqual(self.keypad.asked, 4)

    def test_a_level_chosen_meanwhile_is_the_one_it_returns_to(self):
        real = self.keypad.exchange

        def exchange(report, read):
            answer = real(report, read)
            self.choose(level="low")
            return answer

        self.looks = 3
        TalkLight(exchange, self.listening)._follow()
        self.assertEqual(self.levels(), [talk_light._BRIGHT, 1])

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
