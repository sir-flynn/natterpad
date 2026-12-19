"""Run with: uv run python -m unittest discover tests"""
import queue
import threading
import time
import unittest
from types import SimpleNamespace

from vibekey.cleanup import append_words, drop_last_word, spell_names
from vibekey.dictation import Dictation
from vibekey.transcriber import phrase_from_words, select_new_words


class FakeDesktop:
    """Stands in for the typer and the focus lookup. Each window keeps its own text."""

    def __init__(self):
        self.focused = "first"
        self.windows = {"first": "", "second": ""}
        self.behind = {"first": 0, "second": 0}  # characters after the cursor
        self.deleted = 0
        self.moved = 0
        self.activity = None
        self.terminal = True
        self.leave_for = None  # seconds the user is away, from the next deletion or move
        self.on_key = None  # called before each change to the window
        self.switch_after = None  # characters typed before the user changes window

    def typeable(self, text):
        return text

    def type(self, text):
        for char in text:
            self._change(lambda before, char=char: before + char)
        if self.switch_after is not None and len(self.windows["first"]) >= self.switch_after:
            self.focused, self.switch_after = "second", None

    def backspace(self, count):
        self.deleted += count
        if self.on_key:
            self.on_key()
        self._change(lambda before: before[:-count])
        self._leave()

    def move(self, count):
        self.moved += abs(count)
        self.behind[self.focused] -= count
        assert 0 <= self.behind[self.focused] <= len(self.windows[self.focused])
        self._leave()

    def _change(self, edit):
        text = self.windows[self.focused]
        cursor = len(text) - self.behind.get(self.focused, 0)
        self.windows[self.focused] = edit(text[:cursor]) + text[cursor:]

    def _leave(self):
        if self.leave_for:
            self.focused = "second"
            threading.Timer(self.leave_for, setattr, (self, "focused", "first")).start()
            self.leave_for = None

    def delete_word(self):
        self._change(lambda before: drop_last_word(before)[0])

    def window(self):
        return self.focused

    def last_activity(self):
        return self.activity

    def clicks_move_cursor(self):
        return not self.terminal


def timed(text, gap=0.05):
    """Words of 0.2s. A number in brackets sets the silence before the next word."""
    words, now = [], 0.0
    for token in text.split():
        if token.startswith("["):
            now += float(token[1:-1]) - gap
            continue
        words.append((now, now + 0.2, token))
        now += 0.2 + gap
    return words


class EditTest(unittest.TestCase):
    def setUp(self):
        self.desktop = FakeDesktop()
        self.session = Dictation(queue.Queue(), self.desktop, self.desktop, lambda: None, 10.0)
        self.rec = self.utterance()

    def utterance(self, window="first"):
        rec = SimpleNamespace(text="", fallback="", screen="", cuts=[], window=window, disturbed=False, add_space=False,
                              away_at=0.0, typed_at=0.0, retyped=0, behind=0, released_at=time.monotonic())
        self.session._live.append(rec)
        return rec

    def say(self, text, rec=None):
        self.session.add_words(rec or self.rec, text)

    def settle(self, reviewed, rec=None):
        rec = rec or self.rec
        done = self.session.settle(rec, reviewed)
        self.session.finish_job(rec)
        return done

    def come_back_soon(self):
        timer = threading.Timer(0.2, setattr, (self.desktop, "focused", "first"))
        timer.start()
        self.addCleanup(timer.join)

    def check(self, first, second="", deleted=None):
        self.assertEqual(self.desktop.windows, {"first": first, "second": second})
        if deleted is not None:
            self.assertEqual(self.desktop.deleted, deleted)

    def test_only_the_changed_tail_is_retyped(self):
        self.say("I went home then slept")
        self.settle("I went home then, slept.")
        self.check("I went home then, slept. ", deleted=len(" slept"))

    def test_unchanged_or_empty_review_deletes_nothing(self):
        for reviewed in ("Hello there.", ""):
            rec = self.utterance()
            self.say("Hello there.", rec)
            self.settle(reviewed, rec)
        self.check("Hello there. Hello there. ", deleted=0)

    LONG = "I went home than we had some dinner and later on everyone slept"

    def test_only_the_mistakes_are_touched(self):
        self.say(self.LONG)
        self.settle(self.LONG.replace("home than", "home, then") + ".")
        self.check("I went home, then we had some dinner and later on everyone slept. ", deleted=1)
        self.assertEqual(self.desktop.behind["first"], 0)

    def test_retype_setting_uses_no_arrow_keys(self):
        self.session = Dictation(queue.Queue(), self.desktop, self.desktop, lambda: None, 10.0, in_place=False)
        self.session._live.append(self.rec)
        self.say(self.LONG)
        self.settle(self.LONG.replace("than", "then"))
        self.check(self.LONG.replace("than", "then") + " ")
        self.assertEqual(self.desktop.moved, 0)

    def test_leaving_while_the_cursor_is_back_at_a_mistake(self):
        fixed = self.LONG.replace("than", "then")
        for terminal, expected in ((True, fixed + " "), (False, self.LONG + " ")):
            with self.subTest(terminal=terminal):
                self.setUp()
                self.desktop.terminal = terminal
                self.say(self.LONG)
                self.desktop.leave_for = 0.1
                self.settle(fixed)
                self.check(expected)
                self.assertEqual(self.rec.behind, 0)

    def test_cancel_after_an_interrupted_correction_returns_to_the_end(self):
        self.say(self.LONG)
        self.desktop.move(-20)
        self.rec.behind = 20
        self.session.cancel()
        self.check(self.LONG.removesuffix("slept"))

    def test_cancelled_word_stays_deleted(self):
        self.say("Send it now")
        self.session.cancel()
        self.settle("Send it, now.")
        self.check("Send it, ")

    def test_cancelled_word_is_found_mid_phrase(self):
        self.say("Send it to old John")
        self.session.cancel()
        self.session.cancel()
        self.say("Jane today")
        self.settle("Send it to old John, Jane today.")
        self.check("Send it to Jane today. ")

    def test_revert_leaves_earlier_text(self):
        self.say("One")
        self.settle("One.")
        rec = self.utterance()
        self.say("oops", rec)
        self.session.revert(rec)
        self.check("One. ")

    def test_keypad_key_stops_the_review_edit(self):
        self.say("Run the tests")
        self.session.disturb()
        self.settle("Run the test.")
        self.check("Run the tests", deleted=0)

    def test_ordinary_key_does_not_join_the_next_phrase(self):
        self.say("Run the tests")
        self.session.disturb(add_space=True)
        self.settle("Run the test.")
        self.say("then commit", self.utterance())
        self.check("Run the tests Then commit", deleted=0)

    def test_no_space_once_the_cursor_may_have_moved(self):
        for order in ((True, False), (False, True)):
            with self.subTest(order):
                self.setUp()
                self.say("Run the tests")
                for add_space in order:
                    self.session.disturb(add_space)
                self.settle("Run the test.")
                self.check("Run the tests", deleted=0)

    def test_keyboard_or_mouse_stops_the_review_edit(self):
        self.say("Run the tests")
        self.desktop.activity = time.monotonic() + 1
        self.settle("Run the test.")
        self.check("Run the tests ", deleted=0)

    def test_own_typing_is_not_mistaken_for_the_user(self):
        self.say("Run the tests")
        self.desktop.activity = self.rec.typed_at + 0.05
        self.settle("Run the test.")
        self.check("Run the test. ")

    def test_phrase_waits_for_its_window(self):
        self.say("Run the tests")
        self.desktop.focused = "second"
        self.say("now please")
        self.session.disturb()
        self.session.cancel()
        self.check("Run the tests")
        self.come_back_soon()
        self.assertTrue(self.settle("Run the test now, please."))
        self.check("Run the test now, please. ")

    def test_window_change_while_typing(self):
        self.desktop.switch_after = 10
        self.say("the whole backlog typed after a pause")
        self.assertEqual(self.desktop.windows["second"], "")
        self.come_back_soon()
        self.settle("The whole backlog, typed after a pause.")
        self.check("The whole backlog, typed after a pause. ")

    def test_held_words_survive_a_keypad_key(self):
        self.say("First half")
        self.session.disturb()
        self.desktop.focused = "second"
        self.say("second half")
        self.come_back_soon()
        self.settle("First half, second half.")
        self.check("First half second half", deleted=0)

    def test_failed_lookup_does_not_count_as_back(self):
        self.say("Run the tests")
        self.desktop.focused = None
        self.desktop.windows[None] = ""
        self.come_back_soon()
        self.settle("Run the test.")
        self.assertEqual(self.desktop.windows[None], "")
        self.check_only_first("Run the test. ")

    def check_only_first(self, text):
        self.assertEqual(self.desktop.windows["first"], text)

    def test_new_phrase_elsewhere_drops_the_old_one(self):
        self.say("Run the tests")
        self.desktop.focused = "second"
        new = self.utterance("second")
        self.assertFalse(self.settle("Run the test."))
        self.say("Hello", new)
        self.session.cancel()
        self.say("goodbye for now", new)
        self.settle("Hello, goodbye for now.", new)
        self.check("Run the tests", "goodbye for now. ")

    def test_new_phrase_in_the_same_window_keeps_the_old_one(self):
        self.say("First bit")
        self.desktop.focused = "second"
        self.say("more")
        self.desktop.focused = "first"
        new = self.utterance()
        self.assertTrue(self.settle("First bit more."))
        self.say("second", new)
        self.check("First bit more. Second")

    def test_returning_to_an_app_where_clicks_move_the_cursor(self):
        self.desktop.terminal = False
        self.say("Run the tests")
        self.desktop.focused = "second"
        self.say("now please")
        self.come_back_soon()
        self.settle("Run the test now, please.")
        self.check("Run the tests now please ", deleted=0)

    def test_mouse_use_on_return_keeps_the_held_words(self):
        self.say("Run the tests")
        self.desktop.focused = "second"
        self.say("now please")
        self.desktop.activity = time.monotonic() + 60
        self.come_back_soon()
        self.settle("Run the test now, please.")
        self.check("Run the tests now please ", deleted=0)

    def test_name_split_across_a_window_change_keeps_the_held_words(self):
        self.desktop.terminal = False
        self.say("Open What's")
        self.desktop.focused = "second"
        self.say("app now")
        self.say("and reply to Sam")
        self.come_back_soon()
        self.settle("Open WhatsApp now and reply to Sam.")
        self.check("Open What's app now and reply to Sam ", deleted=0)

    def test_cancel_just_after_returning_removes_one_word(self):
        self.say("Run the tests")
        self.desktop.focused = "second"
        self.say("now please")
        self.desktop.focused = "first"
        self.rec.text = "Run the test now, please. "  # the review, not typed yet
        self.session.cancel()
        self.rec.away_at = 0.0
        self.session._sync(self.rec)
        self.check("Run the now please")

    def test_window_change_part_way_through_a_correction(self):
        for terminal, expected in ((True, "We went home, then slept well. "), (False, "I went home then slept well. ")):
            with self.subTest(terminal=terminal):
                self.setUp()
                self.desktop.terminal = terminal
                self.say("I went home then slept well")
                self.desktop.leave_for = 0.2
                self.settle("We went home, then slept well.")
                self.check(expected)

    def test_keypad_key_waits_for_a_correction_to_finish(self):
        self.say("I went home then slept")
        keys = []
        self.desktop.on_key = lambda: keys or keys.append(self.press_other_key())
        self.settle("We went home, then slept.")
        keys[0].join()
        self.check("We went home, then slept. ")

    def press_other_key(self):
        key = threading.Thread(target=self.session.disturb)
        key.start()
        return key

    def test_key_release_is_not_held_up_by_typing(self):
        waits = []

        def release():
            started = time.monotonic()
            self.session.release()
            waits.append(time.monotonic() - started)

        with self.session._typing:
            thread = threading.Thread(target=release)
            thread.start()
            thread.join(1)
        self.assertLess(waits[0], 0.5)

    def test_waiting_does_not_make_the_next_phrase_late(self):
        self.say("One")
        queued = self.utterance()
        queued.released_at = self.rec.released_at = time.monotonic() - 9.9
        self.desktop.focused = "second"
        self.come_back_soon()
        self.settle("One.")
        self.say("two", queued)
        self.settle("Two, again.", queued)
        self.check("One. Two, again. ")

    def test_cancel_never_leaves_half_a_word(self):
        self.desktop.switch_after = 10
        self.say("Run the whole testing suite")
        self.desktop.focused = "first"
        self.session.cancel()
        self.rec.away_at = 0.0
        self.say("now")
        self.check("Run the testing suite now", "")

    def test_late_review_only_adds_the_space(self):
        self.say("Run the tests")
        self.rec.released_at -= 60
        self.settle("Run the test.")
        self.check("Run the tests ")
        late = self.utterance()
        late.released_at -= 60
        self.settle("Nothing was typed live.", late)
        self.check("Run the tests ")

    def test_name_split_between_updates(self):
        self.say("Open What's")
        self.say("app now")
        self.check("Open WhatsApp now")


class CleanupTest(unittest.TestCase):
    def test_names(self):
        self.assertEqual(spell_names("whatsapp's S.C.O.S and git hub"), "WhatsApp's scOS and GitHub")
        self.assertEqual(spell_names("That's cos it’s cos"), "That's cos it’s cos")
        self.assertEqual(spell_names("what's apparent, discos"), "what's apparent, discos")

    def test_live_words(self):
        self.assertEqual(append_words("", "so then"), "So then")
        self.assertEqual(append_words("I saw the", "the cat"), "I saw the cat")
        self.assertEqual(append_words("Send ", "it"), "Send it")

    def test_filler_alone_still_advances(self):
        self.assertEqual(select_new_words([(0.0, 0.3, "Um,")], 0.0, 2.0, False), ("", 0.3))

    def test_review(self):
        cases = {
            "Um, so I want um [0.6] a cat.": "So I want a cat.",
            "I want the [0.6] the cat": "I want the cat.",
            "I went home. [0.6] Um, then I slept": "I went home. Then I slept.",
            "I went home um. [0.6] Then I slept": "I went home. Then I slept.",
            "Call five five 7 7 he had had it": "Call five five 7 7 he had had it.",
            "That is what it is. [0.6] Is it": "That is what it is. Is it.",
            "Take them to the ER": "Take them to the ER.",
            "um": "",
            "We should, um, open it": "We should open it.",
            "I'm done. Um, [2.0] What about you": "I'm done. What about you.",
            "I want. Um, a cat": "I want a cat.",
            "I want Um, the cat": "I want the cat.",
            "I want the. The cat": "I want the cat.",
        }
        for spoken, expected in cases.items():
            with self.subTest(spoken):
                self.assertEqual(phrase_from_words(timed(spoken)), expected)


if __name__ == "__main__":
    unittest.main()
