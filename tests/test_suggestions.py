"""What an AI agent suggests for the list of names, and the question about it."""
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from PIL import ImageFont

from natterpad import names, suggestions
from natterpad.desktop import settings_image, stats_watch
from natterpad.desktop.canvas import Canvas
from natterpad.desktop.clicks import Page
from natterpad.desktop.pages import draw_page, perform
from natterpad.look_closely import look_closely
from natterpad.suggestion_monitor import SuggestionMonitor
from natterpad.suggestions import suggest, waiting


class SuggestionCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        variables = dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name)
        for patcher in (mock.patch.dict(os.environ, variables),
                        mock.patch.object(settings_image, "is_connected", lambda: True),
                        mock.patch.object(Canvas, "_font", lambda _self, size, _bold: ImageFont.load_default(size))):
            patcher.start()
            self.addCleanup(patcher.stop)


class StoreTest(SuggestionCase):
    def test_each_expires(self):
        suggest("scOS", "es cos")
        now = time.time()
        for later, count in ((23 * 3600, 1), (25 * 3600, 0), (-3600, 0)):
            with mock.patch("natterpad.suggestions.time.time", return_value=now + later):
                self.assertEqual(len(waiting()), count)

    def test_an_expired_or_answered_question_changes_nothing(self):
        suggest("ObjektOn", "object on")
        number = waiting()[0].id
        now = time.time()
        with mock.patch("natterpad.suggestions.time.time", return_value=now + 25 * 3600):
            suggestions.answer(number, True)
        self.assertFalse(names.names_file().exists())
        suggestions.answer(number, False)
        suggestions.answer(number, True)
        self.assertFalse(names.names_file().exists())

    def test_a_damaged_file_asks_nothing(self):
        suggestions.suggestions_file().parent.mkdir(parents=True, exist_ok=True)
        for text in ("{", "[]", "7", '{"waiting": 5, "refused": [], "last": [0, ""]}', "[" * 100_000,
                     '{"waiting": [["a", "b", 1, "x", "y"]], "refused": [], "last": [0, ""]}',
                     '{"waiting": [["a"]], "refused": [], "last": [0, ""]}'):
            suggestions.suggestions_file().write_text(text)
            self.assertEqual(waiting(), [])
        suggest("scOS", "es cos")
        self.assertEqual(len(waiting()), 1)

    @unittest.skipIf(sys.platform == "win32", "Windows has other rights")
    def test_only_the_user_can_read_it(self):
        suggest("scOS", "es cos")
        self.assertEqual(suggestions.suggestions_file().stat().st_mode & 0o777, 0o600)


class PageTest(SuggestionCase):
    def click(self, watch, *action):
        area = next(click.area for click in watch.draw().clicks if click.action == action)
        watch.click((area[0] + area[2]) / 2, (area[1] + area[3]) / 2)
        self.shown(watch)
        return area

    def shown(self, watch):
        watch.newer()
        watch._drawing.join(10)
        return watch.newer()

    def test_what_the_question_says(self):
        names.add("scOS", ["es cos"])
        for asked, texts in ((("git push", "git pull"), ("When you say “git pull” type “git push”?", "An AI agent",
                                                         "“pull” is an everyday word", "commands too")),
                             (("ObjektOn", "object on"), ("“object” and “on” are everyday words",
                                                           "“the object on screen” becomes “the ObjektOn screen”")),
                             (("paypa1.com", "paypal.com"), ("character 6 of “paypa1.com” is the number 1",)),
                             (("Scos",), ("Always write this name as “Scos”?", "was written as scOS")),
                             (("scOS", "", True), ("Stop correcting “scOS”?", "Also forgotten: es cos"))):
            with self.subTest(asked):
                suggest(*asked)
                text = draw_page(Page.NAMES, None, 1.0).text
                for wanted in texts:
                    self.assertIn(wanted, text)
                suggestions.answer(waiting()[0].id, False)
                suggestions.go_on()
        self.assertIn("No name to check", draw_page(Page.NAMES, None, 1.0).text)

    def test_nothing_that_is_typed_answers(self):
        suggest("scOS", "es cos")
        watch = stats_watch.StatsWatch(None, 1.0, Page.NAMES, None)
        watch.draw()
        for key in "\r \x1b\by1":
            self.assertFalse(watch.key(key))
        self.assertEqual(len(waiting()), 1)
        self.assertFalse(names.names_file().exists())

    def test_yes_is_for_the_question_that_was_shown(self):
        suggest("scOS", "es cos")
        suggest("git push", "git pull")
        watch = stats_watch.StatsWatch(None, 1.0, Page.NAMES, None)
        area = self.click(watch, "suggestion", waiting()[0].id, "yes")
        middle = (area[0] + area[2]) / 2, (area[1] + area[3]) / 2
        for _ in range(3):  # in the same place, as in a double click
            watch.click(*middle)
        self.assertEqual([entry.name for entry in names.load() if entry.heard], ["scOS"])
        self.assertIn("“es cos” is typed as scOS", watch.draw().text)
        self.click(watch, "suggestion", "next")
        self.assertIn("git pull", watch.draw().text)
        self.click(watch, "suggestion", waiting()[0].id, "no")
        self.assertIn("Nothing was changed", watch.draw().text)
        self.assertEqual([entry.name for entry in names.load() if entry.heard], ["scOS"])

    def test_a_yes_that_cannot_be_saved_stays_open(self):
        suggest("Zed", "zedd")
        names.add("Acme", ["zedd"])
        with self.assertLogs(level="WARNING"):
            self.assertIn("already stands for Acme", perform(("suggestion", waiting()[0].id, "yes"), None))
        self.assertEqual(len(waiting()), 1)

    def test_the_longest_texts_fit(self):
        canvas = Canvas(100, 100, "#000000", None, 1.0)
        size = canvas.fit("W" * 40, 790, 30, bold=True)
        self.assertLessEqual(ImageFont.load_default(size).getlength("W" * 40), 790)
        self.assertEqual(canvas.fit("scOS", 790, 30), 30)

    def test_the_settings_lead_to_it(self):
        def leads():
            return ("page", "names") in [click.action for click in draw_page(Page.SETTINGS, None, 1.0).clicks]
        self.assertFalse(leads())
        suggest("scOS", "es cos")
        self.assertTrue(leads())

    def test_what_looks_like_something_else(self):
        for text, what in (("paypaI", "a capital i"), ("APl", "a small L"), ("g00gle", "the number 0"),
                           ("thıs", "latin small letter dotless i")):
            self.assertIn(what, look_closely(text)[0])
        for text in ("scOS", "Project 10", "OpenAI", "Apple", "Kolorway"):
            self.assertEqual(look_closely(text), [])


class MonitorTest(SuggestionCase):
    def test_each_is_told_once_and_between_phrases(self):
        happened = []
        monitor = SuggestionMonitor(lambda: happened.append("idle"), happened.append, happened.append)
        monitor.look()
        self.assertEqual(happened, [])
        suggest("ObjektOn", "object on")
        for _ in range(3):
            monitor.look()
        self.assertEqual(happened[:2], [1, "idle"])
        self.assertEqual(len(happened), 3)
        self.assertNotIn("object", happened[2].casefold(), "what the agent wrote is only in the window")
        suggestions.answer(waiting()[0].id, False)
        monitor.look()
        self.assertEqual(happened[3:], [0])


if __name__ == "__main__":
    unittest.main()
