"""Run with: uv run python -m unittest discover tests"""
import queue
import threading
import time
import unittest
from types import SimpleNamespace

from natterpad import worker
from natterpad.cleanup import append_words, drop_last_word
from natterpad.dictation import Dictation
from natterpad.name_matcher import spell_names
from natterpad.sessions import Sessions
from natterpad.transcriber import phrase_from_words, select_new_words, whole_words


class FakeDesktop:
    """Stands in for the typer and the focus lookup. Each window keeps its own text."""

    def __init__(self):
        self.focused = "first"
        self.email = False
        self.windows = {"first": "", "second": ""}
        self.deleted = 0
        self.shift = False
        self.activity = None
        self.terminal = True
        self.leave_for = None  # seconds the user is away, from the next deletion
        self.on_key = None  # called before each change to the window
        self.switch_after = None  # characters typed before the user changes window
        self.stop_after = None  # characters of a word that are typed by then

    def typeable(self, text):
        return text

    def type(self, text):
        text = text[:self.stop_after]
        for char in text:
            self.windows[self.focused] += char
        if self.switch_after is not None and len(self.windows["first"]) >= self.switch_after:
            self.focused, self.switch_after, self.stop_after = "second", None, None
        return len(text)

    def backspace(self, count):
        self.deleted += count
        if self.on_key:
            self.on_key()
        self.windows[self.focused] = self.windows[self.focused][:-count]
        if self.leave_for:
            self.focused = "second"
            threading.Timer(self.leave_for, setattr, (self, "focused", "first")).start()
            self.leave_for = None

    def delete_word(self):
        self.windows[self.focused] = drop_last_word(self.windows[self.focused])[0]

    def enter(self):
        if self.shift:
            return False
        self.type("\n")
        return True

    def new_line(self):
        if self.shift:
            return False
        self.windows[self.focused] += "\n"
        return True

    def in_email(self):
        return self.email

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

    def test_confirm_waits_for_the_corrected_phrase(self):
        self.session.add_words(self.rec, "run the test")
        self.assertTrue(self.session.confirm())
        self.assertNotIn("\n", self.desktop.windows["first"])
        self.session.settle(self.rec, "Run the tests.", lambda: None)
        self.session.finish_job(self.rec)
        self.assertEqual(self.desktop.windows["first"], "Run the tests. \n")
        self.assertFalse(self.session.confirm(), "nothing is on its way, so Enter goes straight to the window")

    def test_an_email_is_laid_out_in_the_correction(self):
        self.desktop.email = True
        self.session.add_words(self.rec, "Hi Jo it is done")
        self.session.settle(self.rec, "Hi Jo, it is done.", lambda: None)
        self.assertEqual(self.desktop.windows["first"], "Hi Jo,\n\nIt is done. ")

    def test_an_email_in_another_window_changes_nothing_here(self):
        """The first window may be a terminal, where a new line would run something."""
        self.session.add_words(self.rec, "Hi Jo it is done")
        self.desktop.focused, self.desktop.email = "second", True
        threading.Timer(0.3, lambda: (setattr(self.desktop, "email", False),
                                      setattr(self.desktop, "focused", "first"))).start()
        self.session.settle(self.rec, "Hi Jo, it is done.", lambda: None)
        self.assertEqual(self.desktop.windows, {"first": "Hi Jo, it is done. ", "second": ""})

    def test_our_own_keys_stay_out_of_typing(self):
        sessions, sent = Sessions(self.session), []
        self.assertTrue(sessions.between_keys(lambda: sent.append("free"), 0.01))
        with self.session._typing:
            self.assertFalse(sessions.between_keys(lambda: sent.append("typing"), 0.01))
        self.assertTrue(sessions.between_keys(lambda: sent.append("free again"), 0.01))
        self.assertEqual(sent, ["free", "free again"])

    def test_confirm_elsewhere_is_not_held_back(self):
        self.session.add_words(self.rec, "run")
        self.desktop.focused = "second"
        self.session._typed_at = 0.0  # not just now
        self.assertFalse(self.session.holds_enter())
        self.assertFalse(self.session.confirm())

    def test_confirm_during_a_phrase_without_words(self):
        self.assertTrue(self.session.confirm())
        self.session.revert(self.rec)
        self.assertEqual(self.desktop.windows["first"], "\n")

    def test_confirm_waits_for_shift_and_then_looks_at_the_window_again(self):
        self.session.add_words(self.rec, "run")
        self.session.confirm()
        self.desktop.shift = True
        threading.Timer(0.5, self.switch_and_release_shift).start()
        threading.Timer(1.0, setattr, (self.desktop, "focused", "first")).start()
        self.session.settle(self.rec, "Run.", lambda: None)
        self.assertEqual(self.desktop.windows, {"first": "Run. \n", "second": ""})

    def switch_and_release_shift(self):
        self.desktop.focused = "second"
        self.desktop.shift = False

    def test_an_enter_right_after_the_last_word_is_not_taken_for_a_paste(self):
        self.session.add_words(self.rec, "run")
        self.session.settle(self.rec, "Run.", lambda: None)
        self.session.finish_job(self.rec)
        typed = self.rec.typed_at
        self.assertTrue(self.session.holds_enter())
        self.assertFalse(self.session.confirm())
        self.assertGreaterEqual(time.monotonic() - typed, 0.17, "0.2 s, less a tick of the Windows clock")
        time.sleep(0.03)  # that tick
        self.assertFalse(self.session.holds_enter())

    def test_enter_never_sends_a_phrase_that_lost_its_end(self):
        self.session.add_words(self.rec, "delete the old files")
        self.assertTrue(self.session.confirm())
        self.rec.released_at -= 11
        with self.assertLogs("natterpad", "WARNING"):
            worker._type_new(self.rec, self.session, None, 0.0, final=True)
            self.session.settle(self.rec, "", lambda: None)
        self.assertEqual(self.desktop.windows["first"], "Delete the old files ")

    def test_enter_never_sends_a_phrase_without_the_lost_one_before_it(self):
        later, elsewhere, unknown = self.utterance(), self.utterance("second"), self.utterance(None)
        for rec in (later, elsewhere, unknown):
            rec.confirm = True
        self.session.lose_words(self.rec)
        self.assertEqual([(rec.cut_off, rec.confirm) for rec in (later, elsewhere, unknown)],
                         [(True, False), (False, True), (True, False)])
        self.session.add_words(later, "and send it")
        self.assertTrue(self.session.confirm())
        self.session.settle(later, "", lambda: None)
        self.assertEqual(self.desktop.windows["first"], "And send it ")

    def test_enter_does_not_send_a_phrase_begun_while_one_with_lost_words_waits(self):
        self.session.lose_words(self.rec)
        later = self.utterance()
        self.assertTrue(self.session.confirm())
        self.assertFalse(later.confirm)
        self.session.finish_job(self.rec)
        self.assertTrue(self.session.confirm())
        self.assertTrue(later.confirm, "the user has seen by now what was typed")

    def test_cancel_takes_back_confirm(self):
        self.session.add_words(self.rec, "run the tests")
        self.session.confirm()
        self.session.cancel()
        self.session.settle(self.rec, "Run the tests.", lambda: None)
        self.assertEqual(self.desktop.windows["first"], "Run the ")

    def utterance(self, window="first"):
        rec = SimpleNamespace(text="", fallback="", screen="", cuts=[], window=window, disturbed=False, add_space=False,
                              confirm=False, cut_off=False, complete=False, away_at=0.0, typed_at=0.0, retyped=0,
                              released_at=time.monotonic())
        self.session._live.append(rec)
        return rec

    def say(self, text, rec=None):
        self.session.add_words(rec or self.rec, text)

    def settle(self, reviewed, rec=None):
        rec = rec or self.rec
        self.session.settle(rec, reviewed, lambda: None)
        done = rec.screen == rec.text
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

    def test_a_word_cut_short_by_a_window_change_is_finished_later(self):
        self.desktop.switch_after = self.desktop.stop_after = 3
        self.say("Backlog")
        self.assertEqual(self.desktop.windows, {"first": "Bac", "second": ""})
        self.come_back_soon()
        self.settle("Backlog.")
        self.check("Backlog. ")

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
        for terminal, expected in ((True, "We went home, then slept well. "), (False, "I went home then slept well ")):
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
    def test_words_that_whisper_splits_are_whole_again(self):
        for pieces, expected in (
                ([" Adjust", " mid", "-sentence", "."], "Adjust mid-sentence."),
                ([" Post", "-quantum", " and", "/or", " 1", ".5", " now."], "Post-quantum and/or 1.5 now."),
                ([" Run", " -v", " -", " please."], "Run -v - please."),  # these had a space of their own
                ([" The", " S", "-C", "-O", "-S", " monitor."], "The scOS monitor."),
                ([" I", "-I", "-I", " think", " so."], "I think so."),
                ([" The", "-the", " red", " one."], "The red one."),
                ([" A", " win", "-win."], "A win-win."),
                ([" Bye", "-bye,", " Sam."], "Bye-bye, Sam."),
                ([" Um", "-", " we", " go."], "We go."),
                ([" Uh", "-huh,", " yes."], "Uh-huh, yes."),
                ([" It", " costs", " $5", ".50", " or", " 24", "/7."], "It costs $5.50 or 24/7."),
                (["No", " space", " first."], "No space first.")):
            with self.subTest(expected):
                spoken = [(0.1 * index, 0.1 * index + 0.1, piece) for index, piece in enumerate(pieces)]
                self.assertEqual(phrase_from_words(whole_words(spoken)), expected)

    def test_the_rest_of_a_word_still_comes_after_its_start_was_typed(self):
        pieces = [(0.0, 0.5, " mid"), (0.5, 1.0, "-sentence")]
        self.assertEqual(whole_words(pieces), [(0.0, 1.0, " mid-sentence")])
        for typed_until in (0.5, 0.45):  # its end is heard a little differently each time
            self.assertEqual(select_new_words(whole_words(pieces, typed_until), typed_until, 2.0, True),
                             ("-sentence", 1.0))

    def test_names(self):
        self.assertEqual(spell_names("whatsapp's S.C.O.S and git hub"), "WhatsApp's scOS and GitHub")
        for spelled in ("S -C -O -S", "S, C, O, S", "S. C. O. S", "s c o s", "S -C, -O -S"):
            self.assertEqual(spell_names(f"the {spelled} monitor."), "the scOS monitor.")
        for heard in ("Nutterpad", "natapad", "Natto Pad", "Netopad", "natter pad", "Natter-Pad", "Natta Pad"):
            self.assertEqual(spell_names(f"Restart {heard}'s window."), "Restart Natterpad's window.")
        for text in ("It's not a pad.", "Put a pad on it.", "a neat pad", "natterpads", "Did Nate pad it?", "The NATO pad."):
            self.assertEqual(spell_names(text), text)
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
