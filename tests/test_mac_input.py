"""Real keys and real text boxes. Needs a Mac that lets the tests control it, as GitHub's do."""
import os
import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

if sys.platform != "darwin":
    raise unittest.SkipTest("Mac only")

from ApplicationServices import AXIsProcessTrusted

if not AXIsProcessTrusted() and not os.environ.get("CI"):
    raise unittest.SkipTest("allow this terminal under Accessibility to run the typing tests")

import Quartz
from AppKit import (
    NSApplication, NSApplicationActivationPolicyAccessory, NSEvent, NSEventTypeApplicationDefined, NSWorkspace,
)
from ApplicationServices import kAXErrorCannotComplete
from PyObjCTools import AppHelper

from tests.mac_desktop import TextBoxes, click, press, pump
from natterpad.desktop.actions import Action
from natterpad.desktop.engine import StartError
from natterpad.macos import focus
from natterpad.macos.carbon import is_secure_event_input_enabled
from natterpad.macos.focus import MacFocus, MousePointer
from natterpad.macos.hotkeys import HotKeys
from natterpad.macos.key_codes import CODES, TAB
from natterpad.macos.other_keys import OtherKeys
from natterpad.macos.session import MacDictation
from natterpad.macos.typer import Typer
from natterpad.recording import Recording

_KEY_A = 0


class TerminalFocus(MacFocus):
    def is_terminal(self, window):
        return True


class TypingTest(unittest.TestCase):
    def setUp(self):
        self.boxes = TextBoxes()
        self.addCleanup(self.boxes.close)
        pump(2)
        self.boxes.focus("first")
        self.focus = MacFocus()
        self.typer = Typer(self.focus)

    def shown(self):
        return self.boxes.read()["first"]

    def test_type_and_backspace(self):
        self.typer.type("Café costs £5, it's \"ok\" @home")
        self.assertEqual(self.shown(), "Café costs £5, it's \"ok\" @home")
        self.typer.backspace(5)
        self.typer.type("work")
        self.assertEqual(self.shown(), "Café costs £5, it's \"ok\" work")

    def test_a_new_line(self):
        self.typer.type("Hi Jo,")
        self.typer.new_line()
        self.typer.type("it is done")
        self.assertEqual(self.shown().replace("\u2028", "\n"), "Hi Jo,\nit is done")

    def test_one_backspace_for_every_character(self):
        text = self.typer.typeable("naïve ½ ﬁ 한국 日本 ไทย ñ Å ≠ € क्षि")
        self.typer.type("x" + text)
        self.assertEqual(self.shown(), "x" + text)
        self.typer.backspace(len(text))
        self.assertEqual(self.shown(), "x")

    def test_held_command_does_not_delete_lines(self):
        self.typer.type("keep these words abc")
        press(0x37, True, Quartz.kCGEventFlagMaskCommand)
        self.addCleanup(press, 0x37, False, 0)
        self.typer.backspace(3)
        self.typer.type("v")
        self.assertEqual(self.shown(), "keep these words v")

    def test_long_text_keeps_its_order(self):
        text = " ".join(f"word{index}" for index in range(300))
        self.typer.type(text)
        self.assertEqual(self.shown(), text)

    def test_delete_word(self):
        self.typer.type("hello big world")
        self.typer.delete_word()
        self.assertEqual(self.shown(), "hello big ")

    def test_windows_are_told_apart(self):
        first = self.focus.window()
        self.assertEqual(self.focus.window(), first)
        self.boxes.focus("second")
        second = self.focus.window()
        self.assertNotEqual(second, first)
        self.assertEqual(second.partition(":")[0], first.partition(":")[0], "the same app")
        self.boxes.focus("first")
        self.assertEqual(self.focus.window(), first)

    def test_a_busy_app_keeps_its_window(self):
        window = self.focus.window()
        with mock.patch.object(focus, "AXUIElementCopyAttributeValue", return_value=(kAXErrorCannotComplete, None)):
            self.assertEqual(self.focus.window(), window)
            unseen = MacFocus()
            self.assertIsNone(unseen.window())
            self.assertFalse(unseen.is_terminal(None))
            Typer(unseen).type("still typed")
        self.assertEqual(self.shown(), "still typed")

    def test_an_unknown_app_is_protected_while_keys_are_hidden(self):
        with mock.patch.object(self.focus, "_app", return_value=None):
            self.assertFalse(self.focus.in_password_field())
            self.assertIsNone(self.focus.window())
            with mock.patch.object(focus, "is_secure_event_input_enabled", return_value=True):
                self.assertTrue(self.focus.in_password_field())
                self.assertNotEqual(self.focus.window(), self.focus.window())

    def test_a_click_somewhere_unknown_counts(self):
        with mock.patch.object(self.focus, "window_at", return_value=""):
            self.assertEqual(MousePointer(self.focus).window(), self.focus.window())

    def test_clicks_and_the_window_under_the_pointer(self):
        pointer = MousePointer(self.focus)
        self.assertFalse(pointer.clicked())
        height = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.height
        click(250, height - 350)  # inside the first window, which is measured from the bottom of the screen
        pump(0.5)
        self.assertTrue(pointer.clicked())
        self.assertFalse(pointer.clicked())
        self.assertEqual(pointer.window(), self.focus.window())

    def test_a_noted_key_still_arrives(self):
        seen = []
        self.assertTrue(OtherKeys(lambda: seen.append(True)).ensure_running())
        pump(0.5)
        press(_KEY_A, True, 0)  # 0, because the F keys of earlier tests leave Fn held
        press(_KEY_A, False, 0)
        self.assertEqual((self.shown(), seen), ("a", [True]))

    def test_password_field_is_a_different_place(self):
        normal = self.focus.window()
        self.boxes.focus("secret")
        self.assertTrue(is_secure_event_input_enabled())
        self.assertTrue(self.focus.in_password_field())
        self.assertNotEqual(self.focus.window(), self.focus.window(), "no phrase can belong to it")
        self.boxes.focus("first")
        self.assertFalse(self.focus.in_password_field())
        self.assertEqual(self.focus.window(), normal)

    def test_phrase_waits_for_its_window(self):
        self.leave_and_return(self.focus, "second", "Run the tests now ")

    def test_terminal_phrase_is_also_corrected(self):
        self.leave_and_return(TerminalFocus(), "second", "Run the test now. ")

    def test_nothing_is_typed_into_a_password_field(self):
        self.leave_and_return(self.focus, "secret", "Run the tests now ")

    def leave_and_return(self, focus, elsewhere, expected):
        session = MacDictation(queue.Queue(), self.typer, focus, lambda: None, 60.0)
        rec = Recording(lambda _feed: SimpleNamespace(close=lambda: None))
        self.addCleanup(rec.abort)
        rec.window = focus.window()
        session.add_words(rec, "run the tests")
        self.assertEqual(self.shown(), "Run the tests")
        self.boxes.focus(elsewhere)
        session.add_words(rec, "now")
        worker = threading.Thread(target=session.settle, args=(rec, "Run the test now.", lambda: None))
        worker.start()
        pump(1)
        self.assertEqual(self.shown(), "Run the tests")
        self.boxes.focus("first")
        pump(1.5)
        worker.join(timeout=5)
        self.assertEqual(self.boxes.read(), {"first": expected, "second": "", "secret": ""})


class KeysTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = NSApplication.sharedApplication()
        cls.app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)

    def run_events(self, *actions):
        """Run the app's event loop while each action happens in turn."""
        waiting = [*actions, self.stop]

        def step():
            waiting.pop(0)()
            if waiting:
                AppHelper.callLater(0.3, step)

        AppHelper.callLater(0.3, step)
        self.app.run()

    def stop(self):
        """Not AppHelper.stopEventLoop, which would end the tests as if they had all passed."""
        self.app.stop_(None)  # takes effect after one more event
        self.app.postEvent_atStart_(
            NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
                NSEventTypeApplicationDefined, (0, 0), 0, 0, 0, None, 0, 0, 0), True)

    def test_hot_keys_are_taken_and_others_are_not(self):
        boxes = TextBoxes()
        self.addCleanup(boxes.close)
        seen = []
        ours = HotKeys(seen.append, "F13", "F14")  # kept, as macOS goes on calling it
        ours.register()
        self.addCleanup(ours.unregister)
        tap = lambda code: (lambda: (press(code, True), press(code, False)))
        self.run_events(lambda: boxes.focus("first"),  # now, because an app takes the focus when it runs
                        tap(CODES["F13"]), tap(CODES["F14"]), tap(CODES["F15"]))
        self.assertEqual(seen, [Action.PRESS, Action.RELEASE, Action.CANCEL])

        seen.clear()
        hidden = []
        self.run_events(lambda: boxes.focus("secret"), lambda: hidden.append(is_secure_event_input_enabled()),
                        lambda: press(CODES["F13"], True), lambda: press(CODES["F13"], False))
        self.assertEqual(hidden, [True])
        self.assertEqual(seen, [Action.PRESS, Action.RELEASE], "a release is seen even from a password field")
        with self.assertRaisesRegex(StartError, "F13"):
            HotKeys(seen.append, "F16", "F13").register()
        others = HotKeys(seen.append, "F16", "F17")
        others.register()  # F16 was given back
        others.unregister()
        seen.clear()
        self.run_events(tap(CODES["F16"]), tap(CODES["F14"]))
        self.assertEqual(seen, [Action.CANCEL], "only the unregistered keys are gone")

    def test_hot_keys_can_be_replaced(self):
        seen = []
        old, new, taken = (HotKeys(seen.append, key, "none") for key in ("F18", "F19", "F20"))
        old.register()
        new.replace(old)
        self.addCleanup(new.unregister)
        blocker = HotKeys(lambda _action: None, "F20", "none")
        blocker.register()
        self.addCleanup(blocker.unregister)
        with self.assertRaisesRegex(StartError, "F20"):
            taken.replace(new)
        self.run_events(*(lambda code=CODES[key], down=down: press(code, down)
                          for key in ("F18", "F19") for down in (True, False)))
        self.assertEqual(seen, [Action.PRESS, Action.RELEASE], "only the new key, which stays when the next is taken")

    def test_other_keys_are_noted_but_not_ours(self):
        seen = []
        keys = OtherKeys(lambda: seen.append(True))
        keys.own_codes = {CODES["F16"], CODES["F17"]}
        self.assertTrue(keys.ensure_running())
        pump(0.5)
        press(CODES["F16"], True)
        press(CODES["F16"], False)
        press(TAB, False, Quartz.kCGEventFlagMaskCommand)
        Typer(MacFocus()).type("our own words")
        pump(0.5)
        self.assertEqual(seen, [])
        press(CODES["F18"], True)
        press(CODES["F18"], False)
        pump(0.5)
        self.assertEqual(seen, [True])
        Quartz.CGEventTapEnable(keys._tap, False)
        self.assertTrue(keys.ensure_running(), "it starts again after macOS stops it")
        pump(0.5)
        seen.clear()  # macOS may have said that it stopped, which counts as a key
        press(CODES["F18"], True)
        press(CODES["F18"], False)
        pump(0.5)
        self.assertEqual(seen, [True])


class TerminalTest(unittest.TestCase):
    """What a program in Apple's Terminal receives."""

    def test_exact_word_is_deleted(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        received = Path(folder.name, "received")
        script = Path(folder.name, "read.command")
        script.write_text(f"#!/bin/sh\nstty raw -echo\nexec cat > '{received}'\n")
        script.chmod(0o700)
        NSWorkspace.sharedWorkspace().openFile_(str(script))
        self.addCleanup(os.system, "pkill -x Terminal")
        pump(8)
        focus = MacFocus()
        self.assertTrue(focus.is_terminal(focus.window()), focus.window())
        self.assertFalse(focus.clicks_move_cursor())
        typer = Typer(focus)
        typer.type("Café costs £5 now")
        typer.delete_word()
        pump(2)
        expected = "Café costs £5 now".encode() + b"\x7f" * len("now")
        self.assertEqual(received.read_bytes(), expected)
        typer.forget()
        typer.delete_word()
        pump(1)
        self.assertEqual(received.read_bytes(), expected + b"\x7f", "Terminal takes Option+Delete as one character")


if __name__ == "__main__":
    unittest.main()
