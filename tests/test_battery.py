import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from natterpad import battery, keypad_link
from natterpad.battery import Battery, read_reply
from natterpad.battery_monitor import BatteryMonitor, Warnings
from natterpad.charging import Charge, _between
from natterpad.desktop.look import Look, with_battery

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


class ChargeTest(unittest.TestCase):
    def follow(self, slowness, first=20):
        """The minutes left at each minute, and those that it really took, on a charger that is so many times slower."""
        charge, told, true = Charge(), [], []
        whole = slowness * _between(first, 100)
        for minute in range(int(whole) + 1):
            percent = next(level for level in range(100, 0, -10)
                           if level == first or slowness * _between(first, level) <= minute)
            told.append(charge.note(Battery(percent, True), 60 * minute).minutes)
            true.append(whole - minute)
        return told, true

    def test_it_counts_down_in_steps_of_ten_percent(self):
        told, true = self.follow(1)
        self.assertEqual(told, sorted(told, reverse=True))
        for left, really in zip(told, true):
            self.assertAlmostEqual(left, really, delta=1.5)

    def test_a_real_charge_is_foretold(self):
        rises = ((20, 0), (30, 24.5), (40, 48.5), (50, 73), (60, 97), (70, 121.6), (80, 145.6), (90, 169.6),
                 (100, 175.6))
        charge = Charge()
        for percent, minute in rises:
            left = charge.note(Battery(percent, True), 60 * minute).minutes
            self.assertAlmostEqual(left, 175.6 - minute, delta=4)

    def test_a_slow_charger_is_noticed_after_two_steps(self):
        told, true = self.follow(2)
        start = int(2 * _between(20, 40)) + 1
        for left, really in zip(told[start:], true[start:]):
            self.assertAlmostEqual(left, really, delta=2)

    def test_it_never_climbs_between_two_steps(self):
        charge = Charge()
        for percent, now in ((20, 0), (30, 600), (40, 1200)):
            charge.note(Battery(percent, True), now)
        waiting = [charge.note(Battery(40, True), 1200 + 60 * minute).minutes for minute in range(90)]
        self.assertEqual(waiting, sorted(waiting, reverse=True))
        self.assertEqual(waiting[-1], round(charge._slowness * _between(50, 100)))

    def test_overdue_or_full(self):
        charge = Charge()
        left = [charge.note(Battery(percent, True), now).minutes for percent, now in ((90, 0), (90, 1e6), (100, 1e6))]
        self.assertEqual(left[1:], [1, 0])

    def test_each_charge_starts_afresh(self):
        charge = Charge()
        for percent, charging, now in ((40, True, 0), (50, True, 1), (60, True, 9e5), (50, False, 1e6)):
            battery = charge.note(Battery(percent, charging), now)
        self.assertIsNone(battery.minutes)
        self.assertEqual(charge.note(Battery(50, True), 1e6 + 1).minutes, round(_between(50, 100)))

    def test_how_it_is_told(self):
        for level, text in ((Battery(45, True, 82), "45%, charging, full in about 1h 20m"),
                              (Battery(45, True, 58), "45%, charging, full in about 1h"),
                              (Battery(99, True, 1), "99%, charging, full in about 5m"),
                              (Battery(100, True, 0), "100%, charging"), (Battery(45, False), "45%")):
            self.assertEqual(str(level), text)

    def test_the_toad_shows_it_only_when_it_has_nothing_better_to_do(self):
        for level, look in ((None, Look.READY), (Battery(11, False), Look.READY), (Battery(10, False), Look.EMPTY),
                              (Battery(5, True), Look.CHARGING)):
            self.assertIs(with_battery(Look.READY, level), look)
            self.assertIs(with_battery(Look.LISTENING, level), Look.LISTENING)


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

    def test_it_is_read_oftener_on_the_charger(self):
        waits = []
        self.monitor._phrase_done = mock.Mock(wait=waits.append)
        for level in (Battery(50, False), Battery(50, True)):
            self.level, self.monitor._read_at = level, None
            with mock.patch("natterpad.battery_monitor.time.sleep", side_effect=[SystemExit]), \
                 self.assertRaises(SystemExit):
                self.monitor._run()
        self.assertEqual(waits, [600, 60])
        self.assertIsNotNone(self.battery.minutes)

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
