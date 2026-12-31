"""What `natterpad styles` tells the user."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad import cli, consent, settings, styles
from natterpad.linux import styles_command
from natterpad.linux.accessibility import TURN_ON
from natterpad.styles import styles_file

_BRAVE = ("Brave Browser", "(3) WhatsApp - Brave")


class FakeFocus:
    def __init__(self, place, *boxes, activity=1.0):
        self._place, self._boxes, self._activity = place, list(boxes), activity

    def place(self):
        return self._place

    def text_box(self):
        return self._boxes.pop(0) if len(self._boxes) > 1 else self._boxes[0]

    def last_activity(self):
        return self._activity


class StylesCommandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.now, self.off = 0.0, False
        for patcher in (mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": folder.name}),
                        mock.patch.object(styles_command, "switched_off", lambda: self.off),
                        mock.patch.object(styles_command.time, "monotonic", lambda: self.now),
                        mock.patch.object(styles_command.time, "sleep", self.pass_time)):
            patcher.start()
            self.addCleanup(patcher.stop)
        styles._parse_all.cache_clear()

    def pass_time(self, seconds):
        self.now += seconds

    def write(self, text):
        styles_file().parent.mkdir(parents=True, exist_ok=True)
        styles_file().write_text(text)

    def run_command(self, *words):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), mock.patch.object(sys, "argv", ["natterpad", "styles", *words]):
            cli.main()
        return output.getvalue()

    def look(self, place, *boxes, **more):
        with mock.patch.object(styles_command, "DesktopFocus", lambda: FakeFocus(place, *boxes, **more)):
            return self.run_command("look")

    def test_the_list(self):
        self.assertIn("No styles are in use.", self.run_command())
        self.assertFalse(styles_file().exists(), "looking makes no file")
        self.write("# help\nwhatsapp=No full stop\nWhatsApp = end with xx\nWhatsApp, Mum = end with xx\n")
        with self.assertLogs("natterpad.styles", "WARNING") as logs:
            shown = self.run_command()
        self.assertTrue(shown.startswith("whatsapp = no full stop\nWhatsApp, Mum = end with xx\n\n"), shown)
        self.assertIn(str(styles_file()), shown)
        self.assertIn("line 3 of styles.txt is not used: an ending needs a person", logs.output[0])

    def test_what_keeps_the_styles_from_working(self):
        shown = self.run_command()
        self.assertNotIn(TURN_ON, shown)
        self.assertNotIn("no effect", shown)
        settings.change("display", "live")
        self.off = True
        shown = self.run_command()
        self.assertIn(TURN_ON, shown)
        self.assertIn("no effect now, as the display setting", shown)

    def test_a_talk_key_that_is_a_combination(self):
        for name, told in (("F9", False), ("Ctrl+J", True)):
            consent.note_shortcut("F9", name)
            for shown in (self.run_command(), self.look(_BRAVE, "Type a message to Mum")):
                self.assertEqual("no effect for what you say with Ctrl+J" in shown, told)

    def test_a_chat_is_told_with_lines_that_work(self):
        shown = self.look(_BRAVE, "Type a message to \u2068Mum\u2069")
        self.assertIn("App: WhatsApp\nPerson: Mum\n", shown)
        lines = [line.strip() for line in shown.splitlines() if " = " in line]
        self.assertEqual(lines, ["WhatsApp, Mum = no full stop, end with xx", "WhatsApp = no full stop"])
        self.assertIn("Your style here: none", shown)
        self.assertEqual(self.now, styles_command._SECONDS, "it answers at once")
        self.write("\n".join(lines))
        self.assertIn(f"Your style here: {lines[0]}", self.look(_BRAVE, "Type a message to Mum"))
        self.assertIn(f"Your style here: {lines[1]}", self.look(_BRAVE, "Type a message to Sam"))

    def test_a_browser_that_needs_a_moment(self):
        self.assertIn("Person: Mum", self.look(_BRAVE, "", "", "Type a message to Mum"))

    def test_why_there_is_no_person(self):
        shown = self.look(_BRAVE, "Search or start a new chat")
        self.assertIn("the text box is only called: Search or start a new chat", shown)
        self.assertNotIn("end with", shown)
        shown = self.look(_BRAVE, "")
        self.assertIn("no text box in use was found", shown)
        self.assertIn("  WhatsApp = no full stop\n", shown)

    def test_why_there_is_no_app(self):
        shown = self.look(("", ""), "")
        self.assertIn("close the app and open it again", shown)
        self.assertNotIn(TURN_ON, shown)
        self.off = True
        self.assertIn(TURN_ON, self.look(("", ""), ""))

    def test_an_app_that_is_no_browser(self):
        self.assertIn("App: Slack\n", self.look(("Slack", "general - Acme"), "Message to Sam"))

    def test_a_desktop_where_styles_have_no_effect(self):
        self.assertIn("Styles have no effect here", self.look(_BRAVE, "", activity=None))
        self.assertNotIn("Styles have no effect here", self.look(_BRAVE, ""))

    def test_names_that_a_website_made_up(self):
        shown = self.look(("Brave", "\x1b]0;\u202eBad\u200b\ud800\x07 - Brave"), "Type a message to \x1b[2J\u202eMum")
        self.assertFalse(any(sign in shown for sign in "\x1b\x07\u202e\u200b\ud800"), repr(shown))
        for title in ("One, two - Brave", "#one - Brave"):
            shown = self.look(("Brave", title), "Type a message to Mum")
            self.assertIn("can't be used in a style", shown)
            self.assertNotIn(" = ", shown)


if __name__ == "__main__":
    unittest.main()
