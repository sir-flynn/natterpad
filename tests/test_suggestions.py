"""What an AI agent suggests for the list of names, and the question about it."""
import json
import os
import random
import sys
import tempfile
import time
import unittest
from unittest import mock

from PIL import ImageFont

from natterpad import names, old_suggestions, open_questions, suggestion_store, suggestions
from natterpad.agent_tools import call
from natterpad.common_words import is_common
from natterpad.desktop import settings_image, stats_watch
from natterpad.desktop.canvas import Canvas
from natterpad.desktop.clicks import Page
from natterpad.desktop.pages import draw_page, perform
from natterpad.look_closely import describe_letters, differences
from natterpad.name_matcher import spell_names
from natterpad.name_rules import check_heard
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
            open_questions.answer(number, True)
        self.assertFalse(names.names_file().exists())
        open_questions.answer(number, False)
        open_questions.answer(number, True)
        self.assertFalse(names.names_file().exists())

    def test_a_damaged_file_asks_nothing(self):
        suggestions.STORE.file().parent.mkdir(parents=True, exist_ok=True)
        now = time.time()
        rows = [["a", 10 ** 400, 0, "x", "y"], ["a", now, 0, "", "y"], ["a", now, 0, "x\u202ey", ""], ["a", now, 0, "x", "\0"],
                ["a", now, 0, "x\ny", ""], ["a", now, 0, "\u05d0\u05d1", ""], ["a", now, 0, "x", "\ud800"],
                ["a", now, 0, "x" * 5000, ""], ["a", now, 0, ["x"], ""], [{}, now, 0, "x", ""], ["a", None, 0, "x", ""],
                ["a", float("nan"), 0, "x", ""], ["a", float("inf"), 0, "x", ""],
                ["a", now, 0, "$(reboot)", "kubectl"], ["a", now, 0, "kubectl", "do not kubectl"], ["a", now, 0, "Dont", ""]]
        planted = [json.dumps({"waiting": [row], "refused": [], "last": [0, ""]}) for row in rows]
        planted += [json.dumps({"waiting": [], "refused": [], "last": last}) for last in ([10 ** 400, "x"], [now, "\u202e"],
                                                                                          [now, 5], [now, "\ud800"], [], 5)]
        for text in (*planted, "9" * 5000, "x" * 100_000, "{", "[]", "7", '{"waiting": 5, "refused": [], "last": [0, ""]}', "[" * 100_000,
                     '{"waiting": [["a", "b", 1, "x", "y"]], "refused": [], "last": [0, ""]}',
                     '{"waiting": [["a"]], "refused": [], "last": [0, ""]}'):
            with self.subTest(text[:80]):
                suggestions.STORE.file().write_text(text)
                self.assertEqual(waiting(), [])
                SuggestionMonitor(self.fail, self.fail, self.fail).look()
                self.assertIn("No question for you", draw_page(Page.NAMES, None, 1.0).text)
                self.assertNotIn("waiting", call("list_names", {})[0])
        suggest("scOS", "es cos")
        self.assertEqual(len(waiting()), 1)

    @unittest.skipIf(sys.platform == "win32", "Windows has other rights")
    def test_only_the_user_can_read_it(self):
        suggest("scOS", "es cos")
        self.assertEqual(suggestions.STORE.file().stat().st_mode & 0o777, 0o600)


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
        for asked, texts in ((("git push", "git pull"), ("When Natterpad hears “git pull” type “git push”?", "An AI agent",
                                                         "“pull” is an everyday word", "also in commands",
                                                         "“ll” becomes “sh”")),
                             (("ObjektOn", "object on"), ("“object” and “on” are everyday words",
                                                           "“c” becomes “k”")),
                             (("Kolorway", "colour way"), ("“colour”, “way” and “color”", "changes too: “color way”")),
                             (("Dropbox",), ("“drop” and “box” are everyday words",)),
                             (("paypa1.com", "paypal.com"), ("“l” (a small L) becomes “1” (the number 1)",
                                                              "this changes a web address")),
                             (("Scos",), ("Always write this name as “Scos”?", "was written as scOS")),
                             (("scOS", "", True), ("Stop correcting “scOS”?", "Also forgotten: es cos"))):
            with self.subTest(asked):
                suggest(*asked)
                text = draw_page(Page.NAMES, None, 1.0).text
                for wanted in texts:
                    self.assertIn(wanted, text)
                open_questions.answer(waiting()[0].id, False)
                open_questions.go_on()
        self.assertIn("No question for you", draw_page(Page.NAMES, None, 1.0).text)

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
        with self.assertLogs(level="WARNING") as logs:
            self.assertIn("already stands for Acme", perform(("suggestion", waiting()[0].id, "yes"), None))
        self.assertEqual(len(waiting()), 1)
        self.assertEqual(logs.output, ["WARNING:natterpad.desktop.pages:a click had no effect: ValueError"])

    def test_a_no_after_a_yes_that_was_half_saved(self):
        for asked in (("scOS", "es cos"), ("scOS", "", True)):
            suggest(*asked)
            number = waiting()[0].id
            with mock.patch.object(suggestion_store, "replace_file", side_effect=OSError(28, "disk full")), \
                    self.assertLogs(level="WARNING"):
                self.assertIn("disk full", perform(("suggestion", number, "yes"), None))
            perform(("suggestion", number, "no"), None)
            self.assertIn("was already made", open_questions.last_answer())

    def test_nothing_that_cannot_be_seen_is_saved(self):
        for name, heard in (("x\u202ey", "zed"), ("Zed", "x\u200by"), ("Zed", "a\0b")):
            with self.assertRaisesRegex(ValueError, "invisible"):
                names.add(name, [heard])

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

    def test_what_differs_is_said(self):
        for heard, name, what in (
                ("microsoft.com", "rnicrosoft.com", "“m” becomes “rn”"), ("wikipedia", "vvikipedia", "“w” becomes “vv”"),
                ("terraform destroy", "terraforrn destroy", "“m” becomes “rn”"), ("github", "githud", "“b” becomes “d”"),
                ("numpy", "numpi", "“y” becomes “i”"), ("npm", "npm5", "“5” is added"),
                ("pseudo", "sudo", "“p” is left out, “e” is left out"), ("intel", "Intel", "only spaces or capitals"),
                ("github", "gıthub", "“ı” (small letter dotless i)"), ("abcdefgh", "xbxdxfxh", "much of it"),
                *((heard, name, "“l” (a small L) becomes “I” (a capital i)") for heard, name in (
                    ("linode.com", "Iinode.com"), ("api.linode.com", "api.Iinode.com"), ("lodash", "Iodash"),
                    ("cloudflare.com", "CIoudflare.com"), ("cloud flare", "CIoudflare")))):
            with self.subTest(name):
                self.assertIn(what, differences(heard, name))
        self.assertEqual(describe_letters("CIoudf1are"), "In the name: Capital letters: C, I. Numbers: 1.")
        self.assertIn("“é”", describe_letters("café"))

    def test_the_check_the_question_and_the_matcher_agree(self):
        """Each text that a yes would change is one that the question shows, and none is an everyday word."""
        rng = random.Random(4)
        words = ("cheque check colour color centre center tokenise tokenize grey gray metre meter tyre tire scoss es cos "
                 "programme program licence license plough plow").split()
        texts = {*words, *(f"{one} {other}" for one in words for other in words)}
        for _ in range(40):
            heard = " ".join(rng.choices(words, k=rng.randint(1, 2)))
            suggestions.STORE.file().unlink(missing_ok=True)
            names.names_file().unlink(missing_ok=True)
            try:
                check_heard(heard)
            except ValueError:
                continue
            suggest("Zedly", heard)
            shown = draw_page(Page.NAMES, None, 1.0).text
            before = {text: spell_names(text) for text in texts}
            open_questions.answer(waiting()[0].id, True)
            for text in texts:
                if spell_names(text) == "Zedly":
                    self.assertIn(f"“{text}”", shown)
                    self.assertFalse(is_common(text), text)
                elif "Zedly" not in spell_names(text):
                    self.assertEqual(spell_names(text), before[text])


class OwnQuestionTest(SuggestionCase):
    def test_what_it_says(self):
        for saying, effect in (("Lovely lovely", "taken for a stutter"), ("Hello hello!", "typed as “Hello, hello”")):
            suggest(saying)
            text = draw_page(Page.NAMES, None, 1.0).text
            self.assertIn(f"Keep both words, and type “{saying}”?", text)
            self.assertIn(effect, text)
            self.assertNotIn("agent", text)
            open_questions.answer(waiting()[0].id, True)
            self.assertIn(saying, names.load_names())
            open_questions.go_on()


    def test_an_agent_never_learns_of_it(self):
        suggest("Perfect perfect")
        open_questions.answer(waiting()[0].id, False)
        suggest("Lovely lovely")
        for name in ("LovelyLovely", "Perfect-perfect"):
            self.assertIn("Suggested", call("teach_name", {"name": name})[0])


class MonitorTest(SuggestionCase):
    def look(self, later=0.0):
        now = time.time()
        with mock.patch("time.time", return_value=now + later):
            SuggestionMonitor(lambda: None, lambda _count: None, lambda _news: None).look()
        return suggestions.STORE.file().read_text(encoding="utf-8")

    def test_what_is_too_old_is_deleted_from_the_file(self):
        with mock.patch.dict(os.environ, NATTERPAD_LEARN="on"):
            suggest("Lovely lovely")
            self.assertIn("ovely", self.look())
            self.assertNotIn("ovely", self.look(25 * 3600))
            suggest("Lovely lovely")
            open_questions.answer(waiting()[0].id, True)
            self.assertIn("ovely", self.look())
            self.assertNotIn("ovely", self.look(61))

    def test_its_own_questions_go_when_they_are_turned_off(self):
        suggest("Lovely lovely")
        suggest("ObjektOn", "object on")
        text = self.look()
        self.assertNotIn("ovely", text)
        self.assertIn("ObjektOn", text)

    def test_only_the_newest_refusals_are_kept(self):
        with mock.patch.object(suggestion_store, "MOST_REFUSED", 2):
            for name in ("Lovely lovely", "Perfect perfect", "Morning morning"):
                suggest(name)
                open_questions.answer(waiting()[0].id, False)
        refused = json.loads(suggestions.STORE.file().read_text(encoding="utf-8"))["refused"]
        self.assertEqual([row[3] for row in refused], ["Perfect perfect", "Morning morning"])

    def test_answers_are_never_lost_by_accident(self):
        """By a damaged file, one that can't be read for a moment, or a clock that is wrong."""
        suggest("Lovely lovely")
        open_questions.answer(waiting()[0].id, False)
        suggest("ObjektOn", "object on")
        path = suggestions.STORE.file()
        whole = self.look(61)
        self.assertIn("ovely", whole)
        self.assertEqual(self.look(-3600), whole)
        path.write_text(whole[:-1], encoding="utf-8")
        self.assertEqual(self.look(25 * 3600), whole[:-1])
        path.write_text(whole, encoding="utf-8")
        with mock.patch("pathlib.Path.read_text", side_effect=PermissionError):
            for change in (lambda: suggest("scOS", "es cos"), lambda: open_questions.answer("a", False),
                           open_questions.go_on, old_suggestions.delete_old):
                self.assertRaises(PermissionError, change)
        self.assertEqual(path.read_text(encoding="utf-8"), whole)

    def test_a_file_that_cant_be_changed_is_logged_once(self):
        monitor = SuggestionMonitor(lambda: None, lambda _count: None, lambda _news: None)
        with mock.patch("natterpad.suggestion_monitor.delete_old", side_effect=PermissionError("lovely")), \
                self.assertLogs("natterpad", "WARNING") as logs:
            monitor.look()
            monitor.look()
        self.assertEqual(len(logs.output), 1)
        self.assertNotIn("lovely", logs.output[0])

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
        open_questions.answer(waiting()[0].id, False)
        monitor.look()
        self.assertEqual(happened[3:], [0])

    def test_its_own_question_is_told_apart_from_an_agents(self):
        told = []
        monitor = SuggestionMonitor(lambda: None, lambda _count: None, told.append)
        with mock.patch.dict(os.environ, NATTERPAD_LEARN="on"):
            suggest("Lovely lovely")
            monitor.look()
            suggest("ObjektOn", "object on")
            monitor.look()
        self.assertEqual(["agent" in text for text in told], [False, True])
        self.assertNotIn("ovely", told[0], "the notice may be read by others")

    def test_an_answer_while_waiting_for_a_phrase_to_end(self):
        told = []
        suggest("scOS", "es cos")
        monitor = SuggestionMonitor(lambda: open_questions.answer(waiting()[0].id, False), lambda _count: None,
                                    told.append)
        monitor.look()
        self.assertEqual(told, [])


if __name__ == "__main__":
    unittest.main()
