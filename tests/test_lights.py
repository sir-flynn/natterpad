"""The keypad's lights follow the settings."""
import os
import unittest
from unittest import mock

from natterpad import keypad_link, lights, settings
from natterpad.lights import Lights, LightSetter


class FakeKeypad:
    """Answers as a real AU05 did."""

    def __init__(self, mode=2, level=21):
        self.mode, self.level = mode, level
        self.awake, self.obeys, self.asked, self.changes = True, True, 0, []

    def exchange(self, report, read):
        self.asked += 1
        if not self.awake:
            return None
        message = keypad_link._decrypt(report[1:])
        if message[3] == 1:
            payload = bytes((0, 0, self.mode, self.level))
        else:
            payload = message[4:8]
            self.changes.append(tuple(payload))
            if self.obeys and payload[0] == 1:
                self.mode = payload[2]
            elif self.obeys:
                self.level = min(21, payload[3])
        return read(keypad_link.pack(bytes((0x81, *message[1:3], 0x10 | message[3])) + payload))


@unittest.skipIf(settings.MACOS, "not on the Mac yet")
class LightsTest(unittest.TestCase):
    def setUp(self):
        self.keypad, self.busy = FakeKeypad(), False
        self.setter = LightSetter(self.keypad.exchange, lambda: self.busy)

    def choose(self, mode, level="high"):
        patcher = mock.patch.dict(os.environ, NATTERPAD_LIGHTS=mode, NATTERPAD_LIGHT_LEVEL=level)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_left_alone_unless_chosen(self):
        self.choose("unchanged")
        self.assertTrue(self.setter.apply())
        self.assertEqual(self.keypad.asked, 0)

    def test_each_choice(self):
        for mode, level, expected in (("on", "low", (1, 1)), ("on", "high", (1, 2)), ("on", "max", (1, 12)),
                                      ("keys", "low", (2, 12)), ("off", "low", (0, 12))):
            with self.subTest(mode=mode, level=level):
                self.choose(mode, level)
                self.assertTrue(self.setter.apply())
                self.assertEqual((self.keypad.mode, self.keypad.level), expected)

    def test_nothing_is_written_when_they_are_right_already(self):
        self.keypad.mode, self.keypad.level = 1, 2
        self.choose("on")
        self.assertTrue(self.setter.apply())
        self.assertEqual(self.keypad.changes, [])

    def test_never_during_a_phrase(self):
        self.busy = True
        self.choose("on")
        self.assertFalse(self.setter.apply())
        self.assertEqual(self.keypad.asked, 0)

    def test_a_sleeping_keypad_is_asked_again_later_but_a_new_choice_at_once(self):
        self.keypad.awake = False
        self.choose("on")
        with mock.patch.object(lights.time, "monotonic", return_value=100.0) as clock:
            self.assertFalse(self.setter.apply())
            self.assertFalse(self.setter.apply())
            self.assertEqual(self.keypad.asked, 1)
            self.choose("off")
            self.assertFalse(self.setter.apply())
            self.assertEqual(self.keypad.asked, 2)
            self.keypad.awake = True
            clock.return_value += lights._RETRY
            self.assertTrue(self.setter.apply())
        self.assertEqual(self.keypad.mode, 0)

    def test_the_log_says_once_that_the_keypad_does_not_answer_and_when_it_does(self):
        self.keypad.awake = False
        self.choose("on")
        with mock.patch.object(lights, "_RETRY", 0), self.assertLogs("natterpad.lights", "INFO") as logs:
            for _ in range(3):
                self.assertFalse(self.setter.apply())
            self.keypad.awake = True
            self.assertTrue(self.setter.apply())
        self.assertEqual(len(logs.output), 2)
        self.assertIn("did not answer", logs.output[0])
        self.assertIn("after all", logs.output[1])

    def test_no_access_is_mentioned_once(self):
        setter = LightSetter(mock.Mock(side_effect=PermissionError("no")), lambda: False)
        with self.assertLogs("natterpad.lights", "WARNING") as logs:
            for mode in ("on", "off"):
                self.choose(mode)
                self.assertFalse(setter.apply())
        self.assertEqual(len(logs.output), 1)

    def test_unplugged_is_not_a_crash(self):
        self.choose("on")
        self.assertFalse(LightSetter(mock.Mock(side_effect=OSError("gone")), lambda: False).apply())

    def test_a_keypad_that_does_not_obey_is_not_asked_for_ever(self):
        self.keypad.obeys = False
        self.choose("on")
        with self.assertLogs("natterpad.lights", "WARNING"):
            self.assertTrue(self.setter.apply())

    def test_an_answer_to_something_else_is_not_mistaken_for_the_state(self):
        accepted = keypad_link.pack(bytes.fromhex("810b881401000100"))
        self.assertIsNone(lights._read(accepted))
        self.assertEqual(lights._read(keypad_link.pack(bytes.fromhex("810b881100000102"))), Lights(1, 2))

    def test_a_level_that_leaves_them_dark_is_refused(self):
        parse = settings.SETTINGS["light-level"].parse
        self.assertEqual([parse("low"), parse("HIGH"), parse("max")], ["low", "high", "max"])
        for value in ("21", "100", "off"):
            self.assertRaises(ValueError, parse, value)


if __name__ == "__main__":
    unittest.main()
