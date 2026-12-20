import sys
import tempfile
import unittest
from pathlib import Path

from natterpad import battery, keypad_link
from natterpad.battery import Battery, read_reply
from natterpad.battery_monitor import BatteryMonitor, Warnings

if sys.platform == "linux":
    from natterpad.linux.keypad_link import _find


def reply(data="c80f5a00000001", header="81010201"):
    return keypad_link.pack(bytes.fromhex(header + data))


class ProtocolTest(unittest.TestCase):
    def test_question_matches_openvibekey(self):
        repeated = "3890c499a360aaad"
        self.assertEqual(keypad_link.pack(battery._QUESTION).hex(), "55" + ("189309dbea8fc528" + repeated * 7)[:126])

    def test_encryption_can_be_undone(self):
        data = bytes(range(64))
        self.assertEqual(keypad_link._decrypt(keypad_link._encrypt(data)), data)

    def test_level(self):
        self.assertEqual(read_reply(reply()), Battery(90, True))
        self.assertEqual(str(read_reply(reply("c80f0500000000"))), "5%")

    def test_anything_else_is_ignored(self):
        bad = {"empty": b"", "short": reply()[:-1], "other report": b"\x03" + reply()[1:],
               "our own question": keypad_link.pack(battery._QUESTION), "another answer": reply(header="81060201"),
               "101 percent": reply("c80f6500000000"), "no voltage": reply("00005a00000000"),
               "odd charging state": reply("c80f5a00000007"), "noise": bytes([0x55, *range(63)])}
        for name, report in bad.items():
            with self.subTest(name):
                self.assertIsNone(read_reply(report))


class WarningsTest(unittest.TestCase):
    def check(self, *levels):
        warnings = Warnings()
        return [level for level in levels if warnings.due(Battery(abs(level), level < 0))]

    def test_once_at_each_level(self):
        self.assertEqual(self.check(50, 11, 10, 9, 11, 10, 6, 5, 4, 5, 1), [10, 5])

    def test_again_only_after_charging(self):
        self.assertEqual(self.check(10, -8, 9, 5, 90, 10), [10, 9, 5, 10])  # negative: charging

    def test_first_seen_nearly_empty(self):
        self.assertEqual(self.check(3, 2, 9), [3])


class MonitorTest(unittest.TestCase):
    def setUp(self):
        self.level, self.asked, self.busy, self.shown, self.levels = Battery(9, False), 0, False, [], []
        self.monitor = BatteryMonitor(self.ask, lambda: self.busy, self, self.levels.append)

    battery = None

    def show(self, view):
        self.shown.append(view)

    def ask(self):
        self.asked += 1
        if isinstance(self.level, Exception):
            raise self.level
        return self.level

    def test_warns_and_then_leaves_the_keypad_alone(self):
        self.monitor.check()
        self.monitor.check()
        self.assertEqual((self.asked, self.levels, len(self.shown)), (1, [Battery(9, False)], 1))
        self.assertEqual(self.battery, Battery(9, False))
        self.assertIn("9%", self.shown[0].cards[0][0][0])
        self.assertTrue(self.monitor.warning, "so that nothing else takes its place")

    def test_never_during_a_phrase(self):
        self.busy = True
        self.monitor.check()
        self.assertEqual(self.asked, 0)

    def test_no_access_or_no_answer_is_silent_and_tried_again(self):
        for nothing in (PermissionError("no"), None):
            self.level = nothing
            self.monitor.check()
        self.assertEqual((self.asked, self.shown), (2, []))


@unittest.skipUnless(sys.platform == "linux", "Linux only")
class FindTest(unittest.TestCase):
    def test_only_the_settings_interface(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, device, descriptor in (("hidraw0", "0000046D:0000C52B", b"\x06\xfc\xff"),
                                             ("hidraw1", "0000FFF1:000000DD", b"\x05\x0c\x09"),
                                             ("hidraw2", "0000FFF1:000000DD", b"\x06\xfc\xff\x09")):
                entry = Path(folder, name, "device")
                entry.mkdir(parents=True)
                (entry / "uevent").write_text(f"DRIVER=hid-generic\nHID_ID=0003:{device}\n")
                (entry / "report_descriptor").write_bytes(descriptor)
            self.assertEqual(_find(Path(folder)), Path("/dev/hidraw2"))
            self.assertIsNone(_find(Path(folder, "missing")))


if __name__ == "__main__":
    unittest.main()
