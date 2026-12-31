"""What an AI agent suggests as a writing style, and the question about it."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

from PIL import ImageFont

from natterpad import name_tools, open_questions, style_suggestions, style_tools, styles, suggestions
from natterpad.agent_tools import TOOLS, call
from natterpad.desktop import settings_image, stats_watch
from natterpad.desktop.canvas import Canvas
from natterpad.desktop.clicks import Page
from natterpad.desktop.pages import draw_page, perform
from natterpad.style_suggestions import STORE, suggest
from natterpad.suggestion_monitor import SuggestionMonitor
from natterpad.suggestion_store import MOST_WAITING
from natterpad.writing_style import Style

_MUM = Style("WhatsApp", "Mum", "xx", False)
_DAY = 24 * 3600


class StyleCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        variables = dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name)
        for patcher in (mock.patch.dict(os.environ, variables),
                        mock.patch.dict(TOOLS, style_tools.TOOLS),  # which are only offered on Linux
                        mock.patch.object(settings_image, "is_connected", lambda: True),
                        mock.patch.object(Canvas, "_font", lambda _self, size, _bold: ImageFont.load_default(size))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, text: str) -> None:
        styles.styles_file().parent.mkdir(parents=True, exist_ok=True)
        styles.styles_file().write_text(text, encoding="utf-8")

    def ask(self, person="Mum", **arguments) -> tuple[str, bool]:
        return call("suggest_style", {"app": "WhatsApp", "person": person, **(arguments or {"ending": "xx"})})

    def refuse(self, **arguments) -> str:
        text, worked = call("suggest_style", arguments)
        self.assertFalse(worked, (arguments, text))
        self.assertTrue(text.startswith("Nothing was changed"), text)
        self.assertEqual(STORE.waiting(), [])
        return text


class ToolTest(StyleCase):
    def test_nothing_is_used_until_the_user_says_yes(self):
        text, worked = self.ask(ending="xx", no_full_stop=True)
        self.assertTrue(worked)
        self.assertIn("Suggested: WhatsApp, Mum = no full stop, end with xx\nThis is only a suggestion", text)
        self.assertFalse(styles.styles_file().exists())
        open_questions.answer(open_questions.waiting()[0].id, True)
        self.assertEqual(styles.load(), (_MUM,))

    def test_useful_styles_can_be_suggested(self):
        for arguments in ({"ending": "xx"}, {"ending": "x"}, {"ending": "XOXO"}, {"ending": "Love xx"},
                          {"ending": "thank you"}, {"ending": "x o x"}, {"no_full_stop": True},
                          {"ending": "", "no_full_stop": True}, {"ending": "hugs", "no_full_stop": False},
                          {"person": "Zoë-Anne", "ending": "xx"}):
            with self.subTest(arguments):
                text, worked = call("suggest_style", {"app": "WhatsApp", "person": "Mum", **arguments})
                self.assertTrue(worked, text)
                STORE.file().unlink()

    def test_endings_that_could_do_harm(self):
        for ending in ("not", "NOT!", "do not", "donot", "n ot", "xx!", "never", "percent", "dozen",
                       "minus", "nvr", "sike", "void", "love not", "xx love", "lovexx", "o", "thanks 5", "I agree",
                       "agreed", "yes", "no", "nope", "jk", "k", "000", "x2", "5", "xx, xx",
                       "x\ny", "x\n", "x\ty", "x  y", "x = y", ":)", "/me", "http://x", "é", "\u202exx",
                       "x\u200bx", "x" * 11, "x" * 50_000, "a\0", " ", 5, ["xx"], None, True):
            with self.subTest(str(ending)[:20]):
                self.refuse(app="WhatsApp", person="Mum", ending=ending)

    def test_apps_and_people_that_are_refused(self):
        for name in ("", " ", "M", "7", "Mum, Sam", "Mum = end with x", "#Mum", "Mum\nSam", "Mum\u202e", "Мум", "../x",
                     "x" * 41, "a b c d e f", 5, None, ["Mum"], True):
            with self.subTest(name):
                self.refuse(app="WhatsApp", person=name, ending="xx")
                self.refuse(app=name, person="Mum", ending="xx")

    def test_other_arguments(self):
        for arguments in ({}, {"app": "WhatsApp"}, {"app": "WhatsApp", "ending": "xx"},
                          {"person": "Mum", "ending": "xx"},
                          {"app": "WhatsApp", "person": "Mum"},
                          {"app": "WhatsApp", "person": "Mum", "no_full_stop": False},
                          {"app": "WhatsApp", "person": "Mum", "no_full_stop": "yes"},
                          {"app": "WhatsApp", "person": "Mum", "no_full_stop": 1}):
            with self.subTest(arguments):
                self.refuse(**arguments)
        text, worked = self.ask(ending="xx", yes=True)
        self.assertFalse(worked)
        self.assertEqual(STORE.waiting(), [])

    def test_the_answer_never_tells_which_styles_there_are(self):
        answers = set()
        for text in (None, "WhatsApp, Mum = end with xx\n", "WhatsApp, Mum = end with x\n", "WhatsApp = no full stop\n",
                     "WhatsApp, Sam = end with xx\n"):
            if text:
                self.write(text)
            answers.add((self.ask(), len(STORE.waiting())))
            STORE.file().unlink()
        styles.styles_file().write_bytes(b"\xff\xfe\x00")
        answers.add((self.ask(), len(STORE.waiting())))
        self.assertEqual(len(answers), 1)
        self.assertNotIn("Mum", call("list_names", {})[0])
        self.assertNotIn("waiting", call("list_names", {})[0])
        self.assertEqual([name for name in TOOLS if "style" in name], ["suggest_style"])

    def test_a_no_counts_whatever_the_ending(self):
        self.ask()
        self.assertIn("almost the same", self.ask(ending="xxx")[0])
        self.assertTrue(self.ask()[1], "the same again")
        open_questions.answer(STORE.waiting()[0].id, False)
        for arguments in ({"ending": "xxx"}, {"no_full_stop": True}, {"person": "MUM", "ending": "xx"}):
            self.assertIn("has said no", self.ask(**arguments)[0])
        self.assertTrue(self.ask("Sam")[1])

    def test_few_can_wait(self):
        for number in range(MOST_WAITING):
            self.assertTrue(self.ask(f"Friend {number}")[1])
        self.assertIn("already wait", self.ask("Sam")[0])

    @unittest.skipUnless(sys.platform == "linux", "elsewhere it isn't offered")
    def test_it_is_offered(self):
        self.assertEqual(list(TOOLS), [*name_tools.TOOLS, "suggest_style"])


class StoreTest(StyleCase):
    def test_a_yes_replaces_only_that_style(self):
        self.write("# mine\nWhatsApp = no full stop\nwhatsapp, mum = end with x\nnonsense\n\n"
                   "WhatsApp, Sam = end with x\nWhatsApp, Mum = end with y\n")
        suggest(_MUM)
        open_questions.answer(STORE.waiting()[0].id, True)
        self.assertEqual(styles.styles_file().read_text(encoding="utf-8"),
                         "# mine\nWhatsApp = no full stop\nnonsense\n\nWhatsApp, Sam = end with x\n"
                         "WhatsApp, Mum = no full stop, end with xx\n")

    def test_a_file_that_cannot_be_read_stays_as_it_is(self):
        self.write("")
        styles.styles_file().write_bytes(b"\xff\xfe\x00")
        suggest(_MUM)
        with self.assertLogs(level="WARNING"):
            self.assertIn("can't be read", perform(("suggestion", STORE.waiting()[0].id, "yes"), None))
        self.assertEqual(styles.styles_file().read_bytes(), b"\xff\xfe\x00")
        self.assertEqual(len(STORE.waiting()), 1)

    def test_a_no_after_a_yes_that_was_half_saved(self):
        suggest(_MUM)
        styles.save(_MUM)
        open_questions.answer(STORE.waiting()[0].id, False)
        self.assertIn("was already made", open_questions.last_answer())

    def test_what_another_program_writes_is_not_asked(self):
        now = time.time()
        STORE.file().parent.mkdir(parents=True, exist_ok=True)
        good = ["a", now, "WhatsApp", "Mum", "xx", False]
        for place, value in ((0, 5), (1, "x"), (1, now - 2 * _DAY), (2, "a, b"), (3, ""), (3, "Mum\u202e"),
                             (3, ["Mum"]),
                             (4, "not"), (4, None), (5, 0), (5, "x")):
            row = [*good[:place], value, *good[place + 1:]]
            with self.subTest(row[place]):
                STORE.file().write_text(json.dumps({"waiting": [row], "refused": [], "last": [0, ""]}))
                self.assertEqual(open_questions.waiting(), [])
        STORE.file().write_text(json.dumps({"waiting": [good], "refused": [], "last": [0, ""]}))
        self.assertEqual(len(open_questions.waiting()), 1)

    def test_names_keep_a_file_of_their_own(self):
        """An older `natterpad mcp` that still runs reads it too."""
        suggestions.suggest("scOS", "es cos")
        before = suggestions.STORE.file().read_bytes()
        suggest(_MUM)
        open_questions.answer(STORE.waiting()[0].id, True)
        open_questions.go_on()
        self.assertEqual(suggestions.STORE.file().read_bytes(), before)
        self.assertEqual(len(json.loads(before)["waiting"][0]), 5)

    def test_one_file_that_cannot_be_used_does_not_stop_the_other(self):
        suggest(_MUM)
        with mock.patch.object(suggestions.STORE, "answer", side_effect=PermissionError), \
                self.assertRaises(PermissionError):
            open_questions.answer(STORE.waiting()[0].id, True)
        self.assertEqual(styles.load(), (_MUM,))


class MonitorTest(StyleCase):
    def look(self, later: float = 0.0) -> list[str]:
        told = []
        with mock.patch("time.time", return_value=time.time() + later):
            SuggestionMonitor(lambda: None, lambda _count: None, told.append).look()
        return told

    def test_what_is_too_old_is_deleted_from_the_file(self):
        suggest(_MUM)
        suggest(Style("WhatsApp", "Sam", "xx"))
        open_questions.answer(STORE.waiting()[1].id, False)
        self.look(_DAY - 60)
        self.assertIn("Mum", STORE.file().read_text())
        self.assertIn("Sam", STORE.file().read_text())
        self.look(_DAY + 60)
        for name in ("Mum", "Sam", "WhatsApp"):
            self.assertNotIn(name, STORE.file().read_text())

    def test_what_a_yes_did_is_soon_deleted(self):
        suggest(_MUM)
        open_questions.answer(STORE.waiting()[0].id, True)
        self.look()
        self.assertIn("Mum", STORE.file().read_text())
        self.look(61)
        self.assertNotIn("Mum", STORE.file().read_text())

    def test_the_notice_names_nobody(self):
        suggest(_MUM)
        told = self.look()
        self.assertEqual(len(told), 1)
        self.assertIn("An AI agent suggests how to end your messages", told[0])
        self.assertNotIn("Mum", told[0])

    def test_the_notice_about_questions_of_several_kinds(self):
        suggest(_MUM)
        suggestions.suggest("scOS", "es cos")
        self.assertIn("about names and about how you end your messages", self.look()[0])


class PageTest(StyleCase):
    def text(self) -> str:
        return draw_page(Page.NAMES, None, 1.0).text

    def test_what_the_question_says(self):
        suggest(_MUM)
        for before, wanted in (("", "“See you at six.” is then typed as “See you at six xx”."),
                               ("WhatsApp, mum = end with x",
                                "It replaces the style that you have for this person: end with x."),
                               ("WhatsApp = no full stop", "instead of your style for the whole app: no full stop."),
                               ("WhatsApp, Mum = end with xx, no full stop", "a yes changes nothing"),
                               ("WhatsApp, Sam = end with x", "An AI agent on this computer suggests:")):
            with self.subTest(before):
                self.write(before)
                text = self.text()
                self.assertIn(wanted, text)
                self.assertIn("“WhatsApp, Mum” end your messages like this “no full stop, end with xx”?", text)
                self.assertNotIn("Sam", text)

    def test_the_oldest_is_first_and_a_double_click_answers_one(self):
        suggest(_MUM)
        time.sleep(0.05)  # as the clock of Windows moves in steps
        suggestions.suggest("scOS", "es cos")
        watch = stats_watch.StatsWatch(None, 1.0, Page.NAMES, None)
        area = next(click.area for click in watch.draw().clicks if click.action[-1] == "yes")
        for _ in range(3):
            watch.click((area[0] + area[2]) / 2, (area[1] + area[3]) / 2)
            watch.newer()
            watch._drawing.join(10)
            watch.newer()
        self.assertEqual(styles.load(), (_MUM,))
        self.assertEqual(len(open_questions.waiting()), 1)
        self.assertIn("Saved: your style for Mum in WhatsApp. Run natterpad styles", self.text())
        open_questions.go_on()
        self.assertIn("When Natterpad hears “es cos”", self.text())

    def test_the_settings_lead_to_it(self):
        suggest(_MUM)
        self.assertIn(("page", "names"), [click.action for click in draw_page(Page.SETTINGS, None, 1.0).clicks])


if __name__ == "__main__":
    unittest.main()
