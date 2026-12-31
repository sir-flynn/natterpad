"""Turning the keypad's dial."""
import os
import queue
import sys
import threading
import time
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from evdev import InputEvent
from evdev import ecodes as e

from natterpad import dictation
from natterpad.dictation import Dictation
from natterpad.linux.keypad import Keypad
from natterpad.trail import Move


class DialTest(unittest.TestCase):
    def setUp(self):
        self.device, self.out = mock.Mock(), mock.Mock()
        self.other = mock.Mock(side_effect=lambda send=None, move=None: send and send())
        self.keypad = Keypad(self.device, self.out, self.fail, self.fail, self.fail, self.other, self.fail)

    def send(self, setting, *keys):
        """What the window gets."""
        self.device.read_loop.return_value = [InputEvent(0, 0, e.EV_KEY, code, value) for code, value in keys]
        with mock.patch.dict(os.environ, NATTERPAD_DIAL=setting):
            self.keypad.run()
        sent = []
        for name, args, _ in self.out.method_calls:
            if name == "write":
                sent.append(args[1:])
            elif name == "write_event":
                sent.append((args[0].code, args[0].value))
        self.out.reset_mock()
        return sent

    def test_each_click_moves_by_a_word(self):
        for arrow in (e.KEY_LEFT, e.KEY_RIGHT):
            move = [(e.KEY_LEFTCTRL, 1), (arrow, 1), (arrow, 0), (e.KEY_LEFTCTRL, 0)]
            self.assertEqual(self.send("word", *[(arrow, 1), (arrow, 0)] * 2), move * 2)
        self.assertEqual(self.other.call_count, 4, "the cursor has moved each time")

    def test_it_says_what_each_key_does_to_the_text(self):
        for key, move in ((e.KEY_LEFT, Move.LEFT), (e.KEY_RIGHT, Move.RIGHT), (e.KEY_BACKSPACE, Move.BACKSPACE)):
            self.send("word", (key, 1), (key, 0))
            self.assertEqual(self.other.call_args.kwargs["move"], move)
        self.send("letter", (e.KEY_LEFT, 1), (e.KEY_LEFT, 0))
        self.assertEqual(self.other.call_args.kwargs["move"], Move.LETTER)
        self.other.reset_mock()
        self.send("letter", (e.KEY_UP, 1), (e.KEY_UP, 0))
        self.assertNotIn("move", self.other.call_args.kwargs)

    def test_holding_the_dial_down_keeps_deleting(self):
        click = [(e.KEY_BACKSPACE, 1), (e.KEY_BACKSPACE, 0)]
        self.assertEqual(self.send("word", (e.KEY_BACKSPACE, 1), (e.KEY_BACKSPACE, 2), (e.KEY_BACKSPACE, 0)), click * 2)

    def test_by_a_letter(self):
        click = [(e.KEY_LEFT, 1), (e.KEY_LEFT, 0)]
        self.assertEqual(self.send("letter", *click), click)

    def test_a_change_of_setting_in_mid_click(self):
        self.assertEqual(self.send("letter", (e.KEY_LEFT, 1)), [(e.KEY_LEFT, 1)])
        self.assertEqual(self.send("word", (e.KEY_LEFT, 0)), [(e.KEY_LEFT, 0)])
        self.assertEqual(len(self.send("word", (e.KEY_LEFT, 1))), 4)
        self.assertEqual(self.send("letter", (e.KEY_LEFT, 0)), [])

    def test_with_a_modifier_on_the_keypad_itself(self):
        keys = [(e.KEY_LEFTALT, 1), (e.KEY_LEFT, 1), (e.KEY_LEFT, 0), (e.KEY_LEFTALT, 0)]
        self.assertEqual(self.send("word", *keys), keys)

    def test_ctrl_is_let_go_after_a_failure(self):
        self.out.write.side_effect = [None, OSError, None]
        with self.assertLogs("natterpad.linux.keypad", "ERROR"):
            self.assertEqual(self.send("word", (e.KEY_LEFT, 1))[-1], (e.KEY_LEFTCTRL, 0))

    def test_ctrl_never_lands_on_a_word_that_is_being_typed(self):
        written = []
        self.out.write.side_effect = lambda _type, code, value: (written.append((code, value)), time.sleep(0.001))

        def type_text(text):
            written.append(text)
            time.sleep(0.001)
            return len(text)
        typer = mock.Mock(typeable=lambda text: text, type=type_text)
        focus = mock.Mock(window=lambda: "1", last_activity=lambda: None)
        session = Dictation(queue.Queue(), typer, focus, self.fail, stale_seconds=3)
        self.keypad._on_other = session.disturb
        rec = mock.Mock(text="word " * 150, screen="", fallback="", window="1", cut_off=False, confirm=False,
                        away_at=0.0, typed_at=0.0)
        with mock.patch.object(dictation, "_YIELD", 0):
            typing = threading.Thread(target=session._sync, args=(rec,))
            typing.start()
            self.device.read_loop.return_value = [InputEvent(0, 0, e.EV_KEY, e.KEY_LEFT, value) for value in (1, 0)]
            with mock.patch.dict(os.environ, NATTERPAD_DIAL="word"):
                while typing.is_alive():
                    self.keypad.run()
            typing.join()
        held, hit, turns = False, 0, 0
        for item in written:
            if isinstance(item, str):
                hit += held
            elif item[0] == e.KEY_LEFTCTRL:
                held = bool(item[1])
                turns += held
        self.assertEqual(rec.screen, rec.text, "all of it was typed")
        self.assertEqual(hit, 0)
        self.assertGreater(turns, 0)

    def test_other_keys_are_passed_on(self):
        press = [(e.KEY_BACKSPACE, 1), (e.KEY_BACKSPACE, 0)]
        self.assertEqual(self.send("word", *press), press)
