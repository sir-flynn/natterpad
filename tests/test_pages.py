"""The pages of the window, and what clicks on them do."""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from PIL import ImageFont

from natterpad import consent, microphones, settings, stats, suggestions
from natterpad.desktop import canvas, settings_image, stats_screen, stats_watch, typing_speed
from natterpad.desktop.clicks import HEIGHT, WIDTH, Page
from natterpad.desktop.pages import draw_page, perform
from natterpad.version import VERSION

_LOAD, _REMEMBER, _FEEL = stats.load, stats.remember_wpm, stats.remember_feeling


class PagesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.stats = Path(folder.name, "settings.json"), Path(folder.name, "stats.json")
        for patcher in (mock.patch.object(settings, "settings_file", lambda: self.path),
                        mock.patch.object(stats_screen, "with_live", lambda data, _now: data),
                        mock.patch.object(settings, "config_dir", lambda: self.path.parent),
                        mock.patch.object(consent, "_used_before", lambda: False),
                        mock.patch.object(settings_image, "is_connected", lambda: self.keypad),
                        mock.patch.object(stats_watch, "settings_file", lambda: self.path),
                        mock.patch.object(stats_watch, "STATS_FILE", self.stats),
                        mock.patch.object(typing_speed.stats, "load", lambda path=self.stats: _LOAD(path)),
                        mock.patch.object(typing_speed.stats, "remember_wpm", lambda wpm: _REMEMBER(wpm, self.stats)),
                        mock.patch.object(typing_speed.stats, "remember_feeling",
                                          lambda feeling: _FEEL(feeling, self.stats)),
                        mock.patch.object(canvas.Canvas, "_font",
                                          lambda _self, size, _bold: ImageFont.load_default(size))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.keypad = True

    def actions(self, page):
        return [click.action for click in draw_page(page, None, 1.0).clicks]

    def test_every_click_is_inside_the_page_and_apart_from_the_others(self):
        for scale in (0.6, 1, 2):
            for page in Page:
                screen = draw_page(page, None, scale)
                self.assertEqual(screen.picture.size, (round(WIDTH * scale), round(HEIGHT * scale)))
                areas = [click.area for click in screen.clicks]
                for number, (left, top, right, bottom) in enumerate(areas):
                    self.assertTrue(0 <= left < right <= WIDTH * scale and 0 <= top < bottom <= HEIGHT * scale)
                    for other in areas[number + 1:]:
                        self.assertFalse(left < other[2] and other[0] < right and top < other[3] and other[1] < bottom)

    def test_a_microphone_is_chosen_once_there_is_a_key_for_it(self):
        there = [consent.Microphone(f"id {number}", f"Microphone {number} " * 9) for number in range(12)]
        self.addCleanup(microphones.provide, list)
        microphones.provide(lambda: there)
        self.assertEqual({action[0] for action in self.actions(Page.MICROPHONES)}, {"page"})
        self.assertNotIn(("page", "microphones"), self.actions(Page.SETTINGS))
        settings.change("keyboard-key", "F9")
        self.assertIn(("page", "microphones"), self.actions(Page.SETTINGS))
        self.assertIn("6 more", draw_page(Page.MICROPHONES, None, 1.0).text)
        self.test_every_click_is_inside_the_page_and_apart_from_the_others()
        self.assertEqual(perform(("microphone", "id 3"), None), "")
        self.assertEqual(consent.chosen(), there[3])
        self.assertNotIn(("microphone", "id 3"), self.actions(Page.MICROPHONES))
        there.clear()
        self.assertIn("(not connected), chosen", draw_page(Page.MICROPHONES, None, 1.0).text)
        self.assertEqual(perform(("microphone", "id 2"), None), "That microphone is no longer connected.")
        self.assertEqual(perform(("microphone", ""), None), "")
        self.assertIsNone(consent.chosen())

    def test_every_choice_can_be_saved_and_is_then_the_chosen_one(self):
        for _, name, value in [action for action in self.actions(Page.SETTINGS) if action[0] == "set"]:
            self.assertEqual(perform(("set", name, value), None), "")
            self.assertEqual(settings.get(name), value)
            self.assertNotIn(("set", name, value), self.actions(Page.SETTINGS))

    def test_the_mind_page_explains_itself_before_it_is_turned_on(self):
        self.assertIn(("page", "mind"), self.actions(Page.SETTINGS))
        self.assertNotIn(("set", "mind", "on"), self.actions(Page.SETTINGS))
        self.assertIn(("set", "mind", "on"), self.actions(Page.MIND))
        settings.change("mind", "on")
        self.assertIn(("set", "mind", "off"), self.actions(Page.SETTINGS))

    def test_every_setting_on_the_page_exists_somewhere(self):
        known = {"typing-speed", "tray", "lights", "light-level", "talk-light", "dial", *settings.SETTINGS}
        self.assertLessEqual({row.setting for _, rows in settings_image._PANELS for row in rows}, known)

    def test_a_setting_from_the_environment_cannot_be_clicked(self):
        with mock.patch.dict(os.environ, {"NATTERPAD_STATS": "off"}):
            self.assertNotIn(("set", "stats"), [action[:2] for action in self.actions(Page.SETTINGS)])

    def typing(self):
        return [action[1] for action in self.actions(Page.SETTINGS) if action[0] == "typing"]

    def test_the_typing_speed_goes_up_and_down_in_fives(self):
        for speed, down, up in ((40, 35, 45), (68, 65, 70), (62.5, 60, 65), (3, 3, 5), (250, 245, 250)):
            for direction, wanted in (("down", down), ("up", up)):
                _REMEMBER(speed, self.stats)
                self.assertEqual(direction in self.typing(), wanted != speed)
                self.assertEqual(perform(("typing", direction), None), "")
                self.assertIn(f"My own typing speed: {wanted} wpm", draw_page(Page.SETTINGS, None, 1.0).text)

    def test_quick_clicks_on_the_typing_speed_all_count(self):
        watch = stats_watch.StatsWatch(None, 1.0, Page.SETTINGS, None)
        area = next(click.area for click in watch.draw().clicks if click.action == ("typing", "up"))
        for _ in range(3):
            watch.click(area[0] + 1, area[1] + 1)
        self.assertEqual(_LOAD(self.stats)["wpm"], 55)

    def test_a_typing_speed_can_be_typed(self):
        for typed, problem, saved in (("68", "", 68), ("4", "from 5 to 250", 68), ("251", "from 5 to 250", 68),
                                      ("x", "from 5 to 250", 68), ("250", "", 250)):
            self.assertIn(problem, perform(("typing", typed), None))
            self.assertEqual(_LOAD(self.stats)["wpm"], saved)

    def test_a_click_on_the_typing_speed_lets_it_be_typed(self):
        watch = stats_watch.StatsWatch(None, 1.0, Page.SETTINGS, None)
        clicks = {click.action: click.area for click in watch.draw().clicks}

        def click(*action):
            watch.click(clicks[action][0] + 1, clicks[action][1] + 1)
        self.assertFalse(watch.key("6"), "nothing is being typed yet")
        for keys, saved in (("61\b8\r", 68), ("99\x1b", 68), ("\r", 68), ("1234\r", 123)):
            click("ask", "typing")
            self.assertTrue(all([watch.key(key) for key in keys]))
            self.assertEqual(_LOAD(self.stats)["wpm"], saved)
            self.assertFalse(watch.key("\x1b"), "so that Escape closes the window again")
        click("ask", "typing")
        watch.key("7")
        with mock.patch.object(stats_watch, "draw_page") as draw:
            watch.draw()
        self.assertEqual(draw.call_args.args[-1], "7")
        click("set", "updates", "off")
        self.assertEqual((_LOAD(self.stats)["wpm"], settings.saved()["updates"]), (7, "off"), "a click saves it too")

    def test_how_the_mind_feels_is_saved_with_a_click(self):
        self.assertEqual(perform(("feel", "3"), None), "")
        today = date.today().isoformat()
        self.assertEqual(_LOAD(self.stats)["feelings"], {today: 3})

    def test_a_damaged_stats_file_leaves_the_other_settings(self):
        self.stats.write_text('{"days": {}, "hours": [' + "0," * 23 + '0], "wpm": Infinity}')
        self.assertEqual(self.typing(), [])
        self.stats.write_text("{")
        self.assertEqual(self.typing(), [])
        self.assertIn(("set", "stats", "off"), self.actions(Page.SETTINGS))
        with self.assertLogs(level="WARNING"):
            self.assertIn("The stats file is damaged", perform(("typing", "up"), None))
        self.assertEqual(self.stats.read_text(), "{")

    def test_the_tabs_and_the_buttons(self):
        self.assertIn(("page", "settings"), self.actions(Page.STATS))
        self.assertIn(("page", "stats"), self.actions(Page.SETTINGS))
        opened = []
        for what in ("names", "styles"):
            perform(("open", what), opened.append)
        self.assertEqual(opened, ["names", "styles"])

    def test_my_styles_is_only_there_where_styles_work(self):
        for windows, macos in ((False, False), (True, False), (False, True)):
            with mock.patch.multiple(settings_image, WINDOWS=windows, MACOS=macos):
                self.assertIn(("open", "names"), self.actions(Page.SETTINGS))
                self.assertEqual(("open", "styles") in self.actions(Page.SETTINGS), not (windows or macos))

    def test_other_systems_look_as_before(self):
        suggestions.suggest("scOS", "es cos")
        with mock.patch.multiple(settings_image, WINDOWS=True, MACOS=False):
            areas = {click.action: click.area for click in draw_page(Page.SETTINGS, None, 1.0).clicks}
        self.assertEqual(areas["page", "names"][1], areas["open", "names"][1], "side by side")

    def test_a_question_that_waits_has_room_of_its_own(self):
        self.assertNotIn(("page", "names"), self.actions(Page.SETTINGS))
        suggestions.suggest("scOS", "es cos")
        self.assertIn(("page", "names"), self.actions(Page.SETTINGS))
        self.test_every_click_is_inside_the_page_and_apart_from_the_others()

    def test_a_click_shows_with_the_next_drawing(self):
        watch = stats_watch.StatsWatch(None, 1.0, Page.SETTINGS, None)
        screen = watch.draw()
        area = next(click.area for click in screen.clicks if click.action == ("set", "stats", "off"))
        watch.click(area[0] + 1, area[1] + 1)
        self.assertIsNone(watch.newer())
        watch._drawing.join(10)
        self.assertIn("Count my words: Off", watch.newer().text)

    def test_the_version_is_told(self):
        self.assertIn(f"Natterpad {VERSION}", draw_page(Page.SETTINGS, None, 1.0).text)

    def test_a_value_without_a_button_is_told(self):
        settings.change("gpu-sleep", "10")
        with mock.patch.object(settings_image, "_hint", wraps=settings_image._hint) as hint:
            draw_page(Page.SETTINGS, None, 1.0)
            row = next(call.args[0] for call in hint.call_args_list if call.args[0].setting == "gpu-sleep")
        self.assertEqual(settings_image._hint(row, False), "now set to 10")

    def text(self, page):
        return draw_page(page, None, 1.0).text

    def test_the_question_is_answered_with_a_click(self):
        for answer, key, title in (("yes", "F9", "Hold F9 to talk"), ("no", "none", "Only a Vibe Key is recorded")):
            consent.microphone_file().unlink(missing_ok=True)
            self.path.unlink(missing_ok=True)
            self.assertTrue(consent.offer(consent.Microphone("yeti", "Yeti")))
            self.assertIn("No Vibe Key found. Use Yeti while you hold F9?", self.text(Page.QUESTION))
            watch = stats_watch.StatsWatch(None, 1.0, Page.QUESTION, None)
            area = next(click.area for click in watch.draw().clicks if click.action == ("answer", answer))
            for key_press in "\r \x1b":
                self.assertFalse(watch.key(key_press), "a key is never an answer")
            self.assertEqual(settings.keyboard_key(), "none")
            watch.click(area[0] + 1, area[1] + 1)
            self.assertEqual(settings.keyboard_key(), key)
            watch.newer()
            watch._drawing.join(10)
            self.assertIn(title, watch.newer().text)
            self.assertFalse([action for action in self.actions(Page.QUESTION) if action[0] == "answer"])

    def test_the_question_has_no_tab(self):
        self.assertNotIn(("page", "question"), [action for page in Page for action in self.actions(page)])

    def test_the_settings_say_what_a_missing_keypad_changes(self):
        self.assertNotIn("No keypad connected", self.text(Page.SETTINGS))
        before = self.actions(Page.SETTINGS)
        self.keypad = False
        self.assertIn("No keypad connected", self.text(Page.SETTINGS))
        self.assertEqual(self.actions(Page.SETTINGS), before, "it can be plugged in later")

    def test_the_keyboard_key_says_what_it_hears(self):
        self.assertIn("Off, to use another microphone", self.text(Page.SETTINGS))
        settings.change("keyboard-key", "F7")
        self.assertIn("F7, now set to F7", self.text(Page.SETTINGS))
        consent.choose(consent.Microphone("yeti", "Yeti " * 20))
        self.assertIn("Its microphone: Yeti Yeti", self.text(Page.SETTINGS))
        consent.choose(None)
        self.assertIn("Its microphone: as in your sound settings", self.text(Page.SETTINGS))
        consent.note_shortcut("F7", "Ctrl+J")
        self.assertIn("F7, your desktop uses Ctrl+J", self.text(Page.SETTINGS))

    def test_a_key_with_another_job_is_not_offered(self):
        settings.change("cancel-key", "F8")
        self.assertNotIn(("set", "keyboard-key", "F8"), self.actions(Page.SETTINGS))
        self.assertIn(("set", "keyboard-key", "F9"), self.actions(Page.SETTINGS))

    def test_a_double_click_opens_one_terminal(self):
        opened = []
        watch = stats_watch.StatsWatch(None, 1.0, Page.SETTINGS, opened.append)
        area = next(click.area for click in watch.draw().clicks if click.action == ("open", "settings"))
        for _ in range(2):
            watch.click(area[0] + 1, area[1] + 1)
        self.assertEqual(opened, ["settings"])

    def test_a_program_that_is_missing_is_told(self):
        def fail(_what):
            raise OSError("no terminal app was found")
        with self.assertLogs(level="WARNING"):
            self.assertEqual(perform(("open", "settings"), fail), "That didn't work: no terminal app was found")

    def test_a_damaged_file_is_told_and_kept(self):
        watch = stats_watch.StatsWatch(None, 1.0, Page.SETTINGS, None)
        self.path.write_text("{")
        area = next(click.area for click in watch.draw().clicks if click.action[0] == "set")
        with self.assertLogs(level="WARNING") as logs:
            watch.click(area[0] + 1, area[1] + 1)
        self.assertIn("ValueError", logs.output[-1])
        self.assertEqual(self.path.read_text(), "{")
        self.assertIsNone(watch.newer())
        watch._drawing.join(10)
        self.assertTrue(watch.newer().text.startswith("The settings file is damaged."))


if __name__ == "__main__":
    unittest.main()
