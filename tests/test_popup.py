import queue
import random
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import dictation, popup_session, worker
from natterpad.changes import count_changed, mark_changes
from natterpad.cleanup import drop_last_word
from natterpad.other_input import Untold
from natterpad.popup import LOUDEST, card, fade, loudness, plain, stack
from natterpad.popup_session import PopupDictation
from natterpad.trail import Move


class FakeScreen:
    """The desktop, the typer and the pop-up. Deleting is allowed only for Cancel's whole word."""

    def __init__(self):
        self.focused = "first"
        self.email = False
        self.leaves_tab = False  # after the first new line
        self.windows = {"first": "", "second": ""}
        self.activity = None
        self.words = None  # what the pop-up shows
        self.queue = []
        self.marked = []
        self.levels = []
        self.switch_after = None  # letters typed before the user changes window
        self.away_for = 0.005

    def typeable(self, text):
        return text

    def type(self, text):
        for char in text:
            self.windows[self.focused] += char
            if self.switch_after is not None:
                self.switch_after -= 1
                if self.switch_after == 0:
                    self.focused = "second"
                    threading.Timer(self.away_for, setattr, (self, "focused", "first")).start()
        return len(text)

    def backspace(self, count):
        raise AssertionError("nothing should be deleted")

    def delete_word(self):
        self.windows[self.focused] = drop_last_word(self.windows[self.focused])[0]

    def enter(self):
        self.windows[self.focused] += "\n"
        return True

    def new_line(self):
        self.windows[self.focused] += "\n"
        self.email = self.email and not self.leaves_tab
        return True

    def in_email(self):
        return self.email

    def place(self):
        return "", ""

    def text_box(self):
        return ""

    def window(self):
        return self.focused

    def last_activity(self):
        return self.activity

    def clicks_move_cursor(self):
        return True

    def show(self, shown):
        self.queue = ["".join(piece.text for piece in phrase) for phrase in shown.cards]
        self.words = self.queue[-1]
        self.listening = shown.listening
        self.marked = [piece.text for phrase in shown.cards for piece in phrase if piece.corrected]

    def hear(self, level):
        self.levels.append(level)

    def hide(self):
        self.words = None
        self.queue = []


class PopupCase(unittest.TestCase):
    """A pop-up session with one phrase begun."""
    make_screen = FakeScreen

    def setUp(self):
        self.screen = self.make_screen()
        self.session = PopupDictation(queue.Queue(), self.screen, self.screen, self.utterance, 10.0, self.screen,
                                      self.other_input())
        self.rec = self.start()

    def other_input(self):
        return Untold()

    def utterance(self):
        return SimpleNamespace(text="", fallback="", opening="", screen="", cuts=[], window=self.screen.focused,
                               unplaced=False, waiting=None, wait_reason=None, wait_began=0.0, disturbed=False,
                               add_space=False, confirm=False, cut_off=False, complete=False, away_at=0.0,
                               started_at=0.0, typed_at=0.0, other_microphone="",
                               retyped=0, ready_at=0.0, expires_at=0.0, card=(), keypad=True,
                               by_keyboard=False, style=None, plain="",
                               newest=lambda seconds: np.full(1600, 0.1), released=True, wait=time.sleep,
                               released_at=time.monotonic(), release=lambda: None)

    def start(self):
        self.session.press()
        rec = self.session._live[-1]
        self.session.release()
        return rec

    def settle(self, reviewed, rec=None):
        """Correct the phrase and wait for it to be typed. True if it was typed in full."""
        rec = rec or self.rec
        typed = threading.Event()
        self.session.settle(rec, reviewed, typed.set)
        self.session.finish_job(rec)
        typed.wait(8 if rec.text else 0)
        return rec.screen == rec.text

    def phrase(self, text):
        self.assertTrue(self.settle(text, self.start()))

    def dictate(self, text, opening):
        """One more phrase in the window in use, on a desktop that says when a key or the mouse was last used."""
        rec = self.start()
        rec.opening = opening
        self.session.add_words(rec, text)
        self.assertTrue(self.settle(text, rec))


class PopupSessionTest(PopupCase):
    def test_an_email_in_one_go(self):
        self.screen.email = True
        self.assertTrue(self.settle("Hi Jo, the file is attached. Kind regards, Sam."))
        self.assertEqual(self.screen.windows["first"], "Hi Jo,\n\nThe file is attached.\n\nKind regards,\nSam ")

    def test_an_email_in_parts(self):
        self.screen.email, self.screen.activity = True, 0.0
        self.settle("Hi Jo.")
        for text in ("The file is attached.", "Hello Sam, he said.", "Kind regards, Sam."):
            self.phrase(text)
        self.assertEqual(self.screen.windows["first"],
                         "Hi Jo,\n\nThe file is attached. Hello Sam, he said. \n\nKind regards,\nSam ")

    def test_a_sign_off_goes_below_where_the_desktop_says_nothing_of_the_user(self):
        self.screen.email = True
        self.settle("The file is attached.")
        self.phrase("Kind regards, Sam.")
        self.assertEqual(self.screen.windows["first"], "The file is attached. \n\nKind regards,\nSam ")

    def test_no_new_line_once_the_user_has_gone_to_another_tab(self):
        self.screen.email = self.screen.leaves_tab = True
        self.assertTrue(self.settle("Hi Jo, it is done. Kind regards, Sam."))
        self.assertEqual(self.screen.windows["first"], "Hi Jo,\nIt is done. Kind regards, Sam ")

    def test_elsewhere_or_switched_off_an_email_is_typed_as_it_was(self):
        self.assertTrue(self.settle("Hi Jo, it is done. Kind regards, Sam."))
        self.screen.email = True
        with mock.patch.object(dictation, "is_on", return_value=False):
            self.phrase("Hi Jo, it is done. Kind regards, Sam.")
        self.assertNotIn("\n", self.screen.windows["first"])

    def test_the_popup_follows_the_voice_until_the_key_is_released(self):
        rec = self.utterance()
        rec.released = False
        self.screen.levels.clear()
        following = threading.Thread(target=self.session._follow_voice, args=(rec,))
        following.start()
        time.sleep(0.15)
        rec.released = True
        following.join(1)
        self.assertEqual(self.screen.levels[-1], 0)
        self.assertEqual(set(self.screen.levels[:-1]), {LOUDEST})

    def test_the_voice_is_followed_once_for_each_phrase_and_the_next_keeps_its_level(self):
        second = self.utterance()
        second.released = False
        self.session._start_recording = lambda: second
        with mock.patch.object(self.session, "_follow_voice") as follow:
            self.session.press()
            self.session.press()
            time.sleep(0.05)
        follow.assert_called_once_with(second)
        self.screen.levels.clear()
        self.session._follow_voice(self.rec)  # the last phrase's, ending late
        self.assertEqual(self.screen.levels, [])

    def test_words_reach_the_window_once_and_corrected(self):
        self.assertEqual(self.screen.words, "")
        self.session.add_words(self.rec, "move lunch to Friday")
        self.session.add_words(self.rec, "then tell Sam")
        self.assertEqual(self.screen.words, "Move lunch to Friday then tell Sam")
        self.assertEqual(self.screen.windows["first"], "")
        self.assertTrue(self.settle("Move lunch to Friday, then tell Sam."))
        self.assertEqual(self.screen.windows["first"], "Move lunch to Friday, then tell Sam. ")
        self.assertEqual(self.screen.marked, ["Friday,", "Sam."])
        self.assertEqual(self.rec.retyped, len("FridaySam"))

    def test_listening_ends_once_the_key_is_up(self):
        self.session.press()
        self.assertTrue(self.screen.listening)
        self.session.release()
        self.assertFalse(self.screen.listening)

    def test_enter_pressed_early_loses_nothing(self):
        self.session.add_words(self.rec, "run the tests")
        self.session.disturb()
        self.screen.windows["first"] = "sent\n"
        self.settle("Run the test.")
        self.assertEqual(self.screen.windows["first"], "sent\nRun the test. ")

    def test_confirm_waits_until_the_phrase_is_typed(self):
        self.session.add_words(self.rec, "run the tests")
        self.assertTrue(self.session.confirm())
        self.assertEqual(self.screen.words, "Run the tests [Enter]")
        self.assertEqual(self.screen.windows["first"], "")
        second = self.start()
        self.settle("Run the tests.")
        self.assertEqual(self.screen.windows["first"], "Run the tests. \n")
        self.session.add_words(second, "then stop")
        self.settle("Then stop.", second)
        self.assertEqual(self.screen.windows["first"], "Run the tests. \nThen stop. ")
        self.assertFalse(self.session.confirm())

    def test_confirm_while_the_phrase_is_being_typed(self):
        answers, type_at_once = [], self.screen.type

        def type_and_confirm(text):
            type_at_once(text)
            if not answers:
                answers.append(None)
                threading.Thread(target=lambda: answers.append(self.session.confirm())).start()
                time.sleep(0.02)

        self.session.add_words(self.rec, "run all the tests")
        with mock.patch.object(self.screen, "type", type_and_confirm):
            self.settle("Run all the tests.")
        self.assertEqual(answers, [None, True])
        self.assertEqual(self.screen.windows["first"], "Run all the tests. \n")

    def test_cancel_takes_back_confirm(self):
        self.session.add_words(self.rec, "run the tests")
        self.session.confirm()
        self.session.cancel()
        self.settle("Run the tests.")
        self.assertEqual(self.screen.windows["first"], "Run the ")

    def test_cancel_takes_back_confirm_from_a_phrase_without_words(self):
        self.session.add_words(self.rec, "one two")
        second = self.start()
        self.session.confirm()
        self.assertTrue(second.confirm)
        self.session.cancel()
        self.assertFalse(second.confirm)
        self.assertEqual(self.screen.queue, ["One ", ""])

    def test_confirm_is_held_back_while_the_focus_is_not_known(self):
        self.session.add_words(self.rec, "run")
        self.screen.focused = None
        self.assertTrue(self.session.confirm())
        self.screen.focused = "first"
        self.settle("Run.")
        self.assertEqual(self.screen.windows["first"], "Run. \n")

    def test_confirm_and_cancel_when_the_focus_lookup_fails(self):
        self.session.add_words(self.rec, "run the tests")
        with mock.patch.object(self.screen, "window", iter(["first", None, None]).__next__):
            self.assertTrue(self.session.confirm(), "one lookup is enough")
            self.session.cancel()
        self.assertFalse(self.rec.confirm)

    def test_confirm_waits_while_the_window_is_still_being_looked_up(self):
        self.rec.window = None
        self.assertTrue(self.session.confirm())
        self.rec.confirm, self.rec.unplaced = False, True
        self.assertFalse(self.session.confirm(), "it will not be typed, so there is nothing to wait for")

    def test_confirm_during_a_phrase_without_words(self):
        self.assertTrue(self.session.confirm())
        self.session.revert(self.rec)
        self.session.wait_until_typed(3)
        self.assertEqual(self.screen.windows["first"], "\n")

    def test_confirm_never_reaches_another_window(self):
        self.session.add_words(self.rec, "run")
        self.session.confirm()
        self.screen.focused = "second"
        self.assertFalse(self.session.confirm())
        with mock.patch.object(popup_session, "RESUME_SECONDS", 0.3), \
                self.assertLogs("natterpad.popup_session", "WARNING"):
            self.settle("Run.")
        self.assertEqual(self.screen.windows, {"first": "", "second": ""})

    def test_cancel_takes_words_from_the_popup_first(self):
        self.screen.windows["first"] = "before "
        self.session.add_words(self.rec, "send it to John")
        self.session.cancel()
        self.assertEqual(self.screen.words, "Send it to ")
        self.session.add_words(self.rec, "Jane")
        self.settle("Send it to John Jane.")
        self.assertEqual(self.screen.windows["first"], "before Send it to Jane. ")
        self.session.cancel()
        self.assertEqual(self.screen.windows["first"], "before Send it to ")

    def test_words_go_as_they_are_typed_and_the_popup_closes_at_once(self):
        self.session.add_words(self.rec, "one two three four")
        seen, still_showing = [], []
        show = self.screen.show

        def watch(view):
            show(view)
            seen.append([piece.shown for piece in view.cards[0] if piece.text.strip()])

        with mock.patch.object(self.screen, "show", watch):
            self.session.settle(self.rec, "One two three four.", lambda: still_showing.append(self.screen.words))
            self.session.finish_job(self.rec)
            self.session.wait_until_typed(3)
            time.sleep(0.1)
        for expected in ([1, 1, 1, 1], [0.6, 1, 1, 1], [0.3, 0.6, 1, 1], [0, 0.3, 0.6, 1], [0, 0, 0.3, 0.6]):
            self.assertIn(expected, seen)
        self.assertEqual(still_showing, [None], "it is gone by the time the phrase is done")

    def test_cancelling_every_word(self):
        self.session.add_words(self.rec, "hello")
        self.session.cancel()
        self.settle("Hello.")
        self.assertEqual(self.screen.windows["first"], "")
        self.assertIsNone(self.screen.words)

    def test_cancel_with_no_words_yet_deletes_in_the_window(self):
        self.screen.windows["first"] = "one two"
        self.session.cancel()
        self.assertEqual(self.screen.windows["first"], "one ")

    def test_cancel_while_waiting_for_the_window(self):
        self.session.add_words(self.rec, "one two")
        self.screen.focused = "second"
        typing = threading.Thread(target=self.settle, args=("One, two.",))
        typing.start()
        time.sleep(0.2)
        self.assertEqual(self.screen.words, "One, two.")
        self.session.cancel()
        self.screen.focused = "first"
        typing.join(3)
        self.assertEqual(self.screen.windows, {"first": "One, ", "second": ""})

    def test_a_phrase_elsewhere_does_not_drop_the_waiting_one(self):
        self.session.add_words(self.rec, "for the first")
        self.screen.focused = "second"
        other = self.start()
        with mock.patch.object(dictation, "RESUME_DELAY", 0.01):
            self.session.settle(self.rec, "For the first.", lambda: None)
            self.session.add_words(other, "for the second")
            self.assertTrue(self.settle("For the second.", other))
            third = self.start()
            third.window = self.screen.focused = "first"
            self.session.add_words(third, "and more")
            self.assertTrue(self.settle("And more.", third))
        self.assertEqual(self.screen.windows, {"first": "For the first. And more. ", "second": "For the second. "})
        self.assertFalse(self.session.busy)

    def test_the_next_phrase_queues_above_the_one_being_typed(self):
        self.session.add_words(self.rec, "first one")
        self.screen.focused = "second"
        self.session.settle(self.rec, "First one.", lambda: None)
        self.session.finish_job(self.rec)
        self.screen.focused = "first"
        second = self.start()
        self.assertEqual(self.screen.queue, ["First one.", ""])
        self.session.add_words(second, "second one")
        self.assertEqual(self.screen.queue, ["First one.", "Second one"])
        self.session.cancel()
        self.assertEqual(self.screen.queue, ["First one.", "Second "])
        self.assertTrue(self.settle("Second.", second))
        self.assertEqual(self.screen.windows["first"], "First one. Second. ")
        self.assertEqual(self.screen.queue, [], "it closes as soon as the last one is typed")

    def queue_for_two_windows(self, second_window):
        """One phrase waits for the first window while the user is in the second."""
        self.session.add_words(self.rec, "alpha")
        self.screen.focused = "second"
        self.session.settle(self.rec, "Alpha.", lambda: None)
        self.session.finish_job(self.rec)
        other = self.start()
        other.window = second_window
        self.session.add_words(other, "beta")
        return other

    def test_a_phrase_of_unknown_place_is_not_typed_into_a_known_window(self):
        other = self.queue_for_two_windows(None)
        with mock.patch.object(popup_session, "RESUME_SECONDS", 0.3), \
                self.assertLogs("natterpad.popup_session", "WARNING"):
            self.assertFalse(self.settle("Beta.", other))
        self.assertEqual(self.screen.windows, {"first": "", "second": ""})

    def test_a_desktop_that_never_reports_the_focus_still_works(self):
        self.screen.focused = self.rec.window = None
        self.screen.windows[None] = ""
        self.session.add_words(self.rec, "alpha")
        self.assertTrue(self.settle("Alpha."))
        self.assertEqual(self.screen.windows[None], "Alpha. ")

    def test_returning_after_another_phrase_was_typed_still_pauses(self):
        other = self.queue_for_two_windows("second")
        type_at_once = self.screen.type

        def type_slowly(text):
            time.sleep(0.7)  # longer than the pause after returning to a window
            type_at_once(text)
            if text.isspace():  # the end of the phrase
                self.screen.focused = "first"

        self.session.add_words(other, "gamma")
        with mock.patch.object(self.screen, "type", type_slowly):
            self.assertTrue(self.settle("Beta gamma", other))
            returned = time.monotonic()
            self.session.wait_until_typed(5)
        self.assertEqual(self.screen.windows, {"first": "Alpha. ", "second": "Beta gamma "})
        self.assertGreater(self.rec.typed_at - returned, 1.7, "0.5 s before typing, and 1.4 s to type it")

    def test_cancelling_all_of_a_waiting_phrase_drops_it(self):
        self.queue_for_two_windows("second")
        self.session.cancel()
        self.assertEqual(self.screen.queue, ["Alpha.", ""])
        self.session.cancel()
        self.session.wait_until_typed(1)
        self.assertEqual(self.screen.queue, [""])
        self.assertEqual(self.session._finished, [])

    def test_a_typing_failure_does_not_stop_later_phrases(self):
        self.session.add_words(self.rec, "lost")
        with mock.patch.object(self.screen, "type", side_effect=OSError("no keyboard")), \
                self.assertLogs("natterpad.popup_session", "ERROR"):
            self.assertFalse(self.settle("Lost."))
        second = self.start()
        self.session.add_words(second, "kept")
        self.assertTrue(self.settle("Kept.", second))
        self.assertEqual(self.screen.windows["first"], "Kept. ")

    def test_leaving_an_app_that_reports_no_focus(self):
        self.screen.focused = self.rec.window = ""
        self.screen.windows[""] = ""
        self.session.add_words(self.rec, "private note")
        self.screen.focused = "second"
        threading.Timer(0.3, setattr, (self.screen, "focused", "")).start()
        self.assertTrue(self.settle("Private note."))
        self.assertEqual(self.screen.windows, {"first": "", "second": "", "": "Private note. "})

    def test_focus_is_looked_up_again_when_it_is_not_known(self):
        self.screen.activity = time.monotonic() - 1
        for answers, expected in (([None, "first"], "first"), (["", "second"], "second"), (["first"], "first")):
            with self.subTest(answers), mock.patch.object(self.screen, "window", iter(answers).__next__):
                self.session._note_window(self.rec)
                self.assertEqual(self.rec.window, expected)

    def find_window_after_a_gap(self, activity):
        """Press the key while no app reports a window, which one does a little later."""
        self.screen.focused, self.screen.activity = "", activity
        threading.Timer(0.25, setattr, (self.screen, "focused", "second")).start()
        found = self.session._find_window()
        self.screen.focused = "second"
        return found

    def test_the_window_is_found_if_none_is_reported_while_changing_app(self):
        self.assertEqual(self.find_window_after_a_gap(time.monotonic() - 1), "second")

    def test_the_window_after_a_gap_is_not_used_if_the_user_may_have_moved(self):
        self.assertEqual(self.find_window_after_a_gap(time.monotonic() + 0.1), "")
        time.sleep(0.3)
        self.assertEqual(self.find_window_after_a_gap(None), "")

    def test_a_window_that_opens_by_itself_is_not_taken_for_the_one_in_use(self):
        self.assertEqual(self.find_window_after_a_gap(time.monotonic() - 10), "")

    def test_a_desktop_without_focus_is_not_asked_for_ever(self):
        self.screen.focused, self.screen.activity = "", time.monotonic() - 1
        began = time.monotonic()
        self.assertEqual(self.session._find_window(), "")
        self.assertLess(time.monotonic() - began, 1.5)

    def test_a_late_answer_is_not_used_if_the_user_may_have_moved(self):
        for idle, expected in ((None, None), (-1, "second"), (0.05, None)):
            self.rec.window = None
            self.screen.activity = idle and time.monotonic() + idle
            answers = iter([None, "second", "second"])
            with self.subTest(idle), mock.patch.object(self.screen, "window", answers.__next__):
                self.session._note_window(self.rec)
                self.assertEqual(self.rec.window, expected)

    def test_our_own_typing_does_not_make_an_answer_doubtful(self):
        self.screen.activity = self.session._typed_at = time.monotonic() + 0.05
        with mock.patch.object(self.screen, "window", iter([None, "first"]).__next__):
            self.assertEqual(self.session._find_window(), "first")

    def test_the_user_is_told_when_the_window_is_not_known(self):
        self.session.add_words(self.rec, "run")
        with mock.patch.object(self.session, "_find_window", return_value=None):
            self.session._note_window(self.rec)
        self.assertEqual(self.screen.words, "Run [Can't tell which window this is for]")

    def settle_elsewhere(self, pressed_in):
        """Finish a phrase while another window is in use, and wait for the pop-up to say more than its words."""
        self.rec.window, self.screen.focused = pressed_in, "second"
        self.session.add_words(self.rec, "Run")
        self.addCleanup(self.session.cancel)  # or it would go on waiting, and logging, during the next test
        with mock.patch.object(popup_session, "_TELL_AFTER", 0.2), self.assertLogs(popup_session.log, "INFO") as logs:
            self.session.settle(self.rec, "Run", lambda: None)
            self.session.finish_job(self.rec)
            self.assertEqual(self.screen.words, "Run")
            time.sleep(0.8)
        self.assertEqual(self.screen.windows["second"], "")
        self.assertEqual(len(logs.output), 1, logs.output)
        return logs.output[0]

    def test_the_user_is_told_which_window_a_phrase_waits_for(self):
        self.assertIn("another window is in use", self.settle_elsewhere("first"))
        self.assertEqual(self.screen.words, "Run [Waiting for the window where you pressed the key]")
        self.screen.focused = "first"
        time.sleep(0.3)
        self.assertEqual(self.screen.words, "Run")
        time.sleep(0.8)
        self.assertEqual(self.screen.windows["first"], "Run ")
        self.assertIsNone(self.screen.words)

    def test_the_user_is_told_when_no_window_was_reported_at_first(self):
        self.assertIn("no app reported a window", self.settle_elsewhere(""))
        self.assertEqual(self.screen.words, "Run [Can't tell which window this is for]")

    def test_the_user_is_told_when_every_lookup_failed_at_first(self):
        self.assertIn("not known where the key was pressed", self.settle_elsewhere(None))
        self.assertEqual(self.screen.words, "Run [Can't tell which window this is for]")

    def test_a_moment_elsewhere_is_not_mentioned_even_long_after_the_correction(self):
        self.rec.window, self.rec.ready_at = "first", time.monotonic() - 30
        self.screen.focused = "second"
        with self.assertNoLogs(popup_session.log, "INFO"):
            self.session._explain_wait(self.rec)
            self.screen.focused = "first"
            self.session._explain_wait(self.rec)
        self.assertIsNone(self.rec.waiting)

    def test_a_new_reason_for_waiting_is_logged_once_it_has_lasted(self):
        self.rec.window, self.screen.focused = "first", "second"
        with mock.patch.object(popup_session, "_TELL_AFTER", 0.05), self.assertLogs(popup_session.log, "INFO") as logs:
            for focused in ("second", "", "second", ""):
                self.screen.focused = focused
                self.session._explain_wait(self.rec)
                if focused != "second" or not self.rec.waiting:
                    time.sleep(0.1)
                    self.session._explain_wait(self.rec)
        self.assertEqual([line.rpartition(", as ")[2] for line in logs.output],
                         ["another window is in use", "no app reports a window now"])

    def test_the_log_tells_the_reasons_for_waiting_apart(self):
        why = popup_session._why_waiting
        for same in ("7:a", "", None):
            self.assertIsNone(why(same, same))
        self.assertEqual(why("7:a", "7:b"), "another window of the same app is in use")
        self.assertEqual(why("7:a", "77:a"), "another window is in use")
        self.assertEqual(why("7", "77"), "another window is in use")
        self.assertEqual(why("7:a", ""), "no app reports a window now")
        self.assertEqual(why("7:a", None), "the window in use could not be looked up")

    def test_a_phrase_carries_on_the_sentence_after_a_word_was_deleted(self):
        self.screen.activity = 0.0
        self.session.finish_job(self.rec)
        self.dictate("Press the red one.", "press")
        self.dictate("The end is near.", "the")
        self.assertEqual(self.screen.windows["first"], "Press the red one. The end is near. ")
        self.session.cancel()
        self.dictate("Far away.", "far")
        self.assertEqual(self.screen.windows["first"], "Press the red one. The end is far away. ")
        self.session.cancel()
        self.dictate("London.", "")
        self.assertEqual(self.screen.windows["first"], "Press the red one. The end is far London. ")

    def test_a_phrase_put_in_with_the_dial_fits_the_sentence(self):
        for moves, phrase, opening, typed in (
                ([Move.LEFT], "For the monitor.", "for", "for the monitor "),
                ([Move.LEFT], "Really?", "really", "really? "),
                ([Move.LEFT] * 2 + [Move.BACKSPACE] * 2, "For the monitor.", "for", " for the monitor. "),
                ([Move.LEFT] * 3 + [Move.RIGHT], "For the monitor.", "for", " for the monitor"),  # then comes its stop
                ([Move.LEFT] * 2, "For the monitor.", "for", "For the monitor. "),
                ([None, Move.LEFT], "For the monitor.", "for", "For the monitor. ")):  # some other key came first
            with self.subTest(moves=moves, phrase=phrase):
                self.session.finish_job(self.rec)
                self.screen.activity = 0.0
                self.session._trail.forget()
                self.dictate("I agree. Of course.", "")
                self.screen.windows["first"] = ""
                for move in moves:
                    self.session.disturb(send=lambda: None, move=move)
                self.dictate(phrase, opening)
                self.assertEqual(self.screen.windows["first"], typed)

    def test_words_before_a_click_are_not_carried_on(self):
        self.session.finish_job(self.rec)
        self.screen.activity = 0.0
        self.dictate("The end is near.", "the")
        self.session.cancel()
        time.sleep(0.15)
        self.screen.activity = time.monotonic()
        time.sleep(0.35)
        self.dictate("Far away.", "far")
        self.session.cancel()
        self.session.cancel()
        self.dictate("Over there.", "over")
        self.assertTrue(self.screen.windows["first"].endswith("Over there. "))

    def test_a_key_sent_between_words_finds_them_forgotten(self):
        self.session.finish_job(self.rec)
        self.screen.activity = 0.0
        self.dictate("The end is near", "the")
        self.assertTrue(self.session._trail.unfinished)
        found = []
        self.session.disturb(send=lambda: found.append(self.session._trail.unfinished))
        self.assertEqual(found, [False])

    def test_old_words_are_forgotten(self):
        self.session.finish_job(self.rec)
        self.screen.activity = 0.0
        self.dictate("The end is near.", "the")
        self.session.cancel()
        self.session._forget_old()
        self.assertTrue(self.session._trail.unfinished)
        with mock.patch.object(popup_session, "_REMEMBER", -1.0):  # the clock may stand still for a moment
            self.session._forget_old()
        self.assertFalse(self.session._trail.unfinished)

    def test_empty_phrases_do_not_keep_old_words(self):
        self.session.finish_job(self.rec)
        self.screen.activity = 0.0
        with mock.patch.object(popup_session, "_REMEMBER", 0.3):
            self.session._more.set()  # the typing thread was already waiting for longer
            self.dictate("The end is near", "the")
            for _ in range(5):
                time.sleep(0.1)
                self.session._more.set()
            time.sleep(0.05)
            self.assertFalse(self.session._trail.unfinished)

    def test_nothing_is_remembered_where_activity_is_unknown(self):
        self.session.finish_job(self.rec)
        self.screen.activity = None
        self.dictate("The end is near", "the")
        self.assertFalse(self.session._trail.unfinished)

    def test_a_phrase_keeps_its_capital_if_the_cursor_may_have_moved(self):
        self.session.finish_job(self.rec)
        for used in ("key", "unknown", "keypad", "window"):
            with self.subTest(used):
                self.screen.activity, self.screen.focused = 0.0, "first"
                self.screen.windows = {"first": "", "second": ""}
                self.dictate("It is near.", "it")
                self.session.cancel()
                if used == "key":
                    time.sleep(0.15)
                    self.screen.activity = time.monotonic()
                    time.sleep(0.35)
                elif used == "unknown":
                    self.screen.activity = None
                elif used == "keypad":
                    self.session.disturb()
                else:
                    self.screen.focused = "second"
                self.dictate("Far away.", "far")
                self.assertIn("Far away. ", self.screen.windows[self.screen.focused])

    def test_waiting_phrases_give_up_on_their_own_minute(self):
        self.session.add_words(self.rec, "alpha")
        second = self.start()
        self.session.add_words(second, "beta")
        self.screen.focused = "second"
        with mock.patch.object(popup_session, "RESUME_SECONDS", 0.5), \
                self.assertLogs("natterpad.popup_session", "WARNING") as logs:
            self.session.settle(self.rec, "Alpha.", lambda: None)
            self.session.finish_job(self.rec)
            started = time.monotonic()
            self.assertFalse(self.settle("Beta.", second))
        self.assertLess(time.monotonic() - started, 0.95)
        self.assertEqual(len(logs.output), 2)

    def test_an_unknown_focus_is_not_taken_for_the_right_window(self):
        for window, focused, elsewhere in (("", "", False), ("", None, True), ("", "second", True),
                                           (None, None, False), (None, "", True), (None, "second", True)):
            self.rec.window, self.screen.focused = window, focused
            self.assertEqual(self.session._elsewhere(self.rec), elsewhere, (window, focused))

    def test_cancel_while_the_phrase_is_being_typed(self):
        self.session.add_words(self.rec, "move lunch to Friday")
        self.rec.screen, self.screen.windows["first"] = "Move lunch", "Move lunch"
        self.session.cancel()
        self.assertTrue(self.session._sync(self.rec))
        self.assertEqual(self.screen.windows["first"], "Move lunch to ")

    def test_words_survive_a_failed_transcription(self):
        def fail(*_args):
            raise RuntimeError("something else broke")

        self.session.add_words(self.rec, "keep these words")
        jobs = queue.Queue()
        jobs.put(self.rec)
        self.rec.stop = lambda: None
        done = threading.Event()
        with mock.patch.object(worker, "stream_utterance", fail), mock.patch.object(worker, "LiveCount"), \
                self.assertLogs("natterpad.worker", "ERROR"):
            threading.Thread(target=worker.dictation_worker, daemon=True,
                             args=(jobs, mock.Mock(), SimpleNamespace(current=self.session), self.fail, done.set,
                                   self.fail)).start()
            self.assertTrue(done.wait(5))
            self.session.wait_until_typed(5)
        self.assertEqual(self.screen.windows["first"], "Keep these words ")

    def test_enter_pressed_after_words_were_lost_does_not_send_the_rest(self):
        self.session.add_words(self.rec, "delete the old files")
        self.screen.focused = "second"  # so that it has to wait
        worker._keep_words(self.rec, self.session, mock.Mock())
        self.rec.confirm = True
        self.screen.focused = "first"
        self.session.wait_until_typed(5)
        self.assertEqual(self.screen.windows["first"], "Delete the old files ")

    def test_the_phrase_is_shown_again_after_a_notice(self):
        self.session.add_words(self.rec, "hello")
        shown = self.screen.words
        self.screen.hide()
        self.session.show_again()
        self.assertEqual(self.screen.words, shown)

    def test_given_up_or_too_short(self):
        self.session.add_words(self.rec, "oops")
        self.session.revert(self.rec)
        self.session.finish_job(self.rec)
        self.assertIsNone(self.screen.words)
        rec = self.start()
        self.session.add_words(rec, "hello")
        self.screen.focused = "second"
        with mock.patch.object(popup_session, "RESUME_SECONDS", 0.1):
            self.assertFalse(self.settle("Hello.", rec))
        self.assertIsNone(self.screen.words)
        self.assertEqual(self.screen.windows, {"first": "", "second": ""})

    def test_waits_for_the_keyboard_to_be_left_alone(self):
        self.session.add_words(self.rec, "hello")
        self.screen.activity = held = time.monotonic()
        self.settle("Hello.")
        self.assertGreater(time.monotonic() - held, 0.25)
        self.assertEqual(self.screen.windows["first"], "Hello. ")

    def test_a_restless_mouse_does_not_hold_it_up_for_ever(self):
        self.session.add_words(self.rec, "hello")
        self.screen.last_activity = time.monotonic
        with mock.patch.object(popup_session, "_PATIENCE", 0.3):
            self.assertTrue(self.settle("Hello."))
        self.assertEqual(self.screen.windows["first"], "Hello. ")

    def test_second_phrase_after_leaving_in_the_middle_of_a_word(self):
        """Only the rest of the word being typed can follow the user, and no words are lost."""
        rng = random.Random(5)
        words = "the cat, sat. on WhatsApp it's 7 then than extraordinary".split()
        with mock.patch.multiple(dictation, RESUME_DELAY=0.002, _YIELD=0), \
                mock.patch.object(popup_session, "RESUME_POLL", 0.0005):
            for _ in range(400):
                self.setUp()
                phrases = [" ".join(rng.choices(words, k=rng.randint(1, 12))) for _ in range(2)]
                self.screen.switch_after = rng.randint(1, len(" ".join(phrases)) + 2)
                self.say_both(phrases)
                first, second = self.screen.windows["first"], self.screen.windows["second"]
                self.assertLessEqual(len(second.split()), 1)
                wanted = " ".join(phrases) + " "
                self.assertEqual(len(first) + len(second), len(wanted))
                start = next(at for at in range(len(wanted) + 1) if first[:at] + second + first[at:] == wanted)
                self.assertNotIn(" ", wanted[start:start + len(second)].strip())

    def say_both(self, phrases):
        for rec, final in ((self.rec, phrases[0]), (self.start(), phrases[1])):
            rec.window = "first"
            self.session.add_words(rec, final.replace(",", ""))
            self.assertTrue(self.settle(final, rec))


class ViewTest(unittest.TestCase):
    def test_marks(self):
        self.assertEqual(mark_changes("a b c", "a x y c"), [("a", False), (" ", False), ("x", True), (" ", True),
                                                            ("y", True), (" ", False), ("c", False)])
        self.assertEqual(mark_changes("", ""), [])
        self.assertEqual(count_changed("a bb ccc", "a ccc"), 2)

    def test_long_text_keeps_its_end(self):
        shown = "".join(piece.text for piece in plain("word " * 200 + "end"))
        self.assertTrue(shown.startswith("… word ") and shown.endswith("end"))
        self.assertLess(len(shown), 330)
        marked = card(mark_changes("", "word " * 200 + "end"))
        self.assertEqual(marked[-1], ("end", True, 1.0))
        self.assertEqual(plain(""), ())

    def test_fading_a_long_phrase_goes_by_what_is_left(self):
        faded = fade(plain("word " * 200 + "end"), 2)
        self.assertEqual([piece.shown for piece in faded if piece.text.strip()][-5:], [0, 0.3, 0.6, 1, 1])
        self.assertEqual("".join(piece.text for piece in faded),
                         "".join(piece.text for piece in plain("word " * 200 + "end")))

    def test_fading_survives_characters_that_cannot_be_typed(self):
        phrase = SimpleNamespace(card=plain("It costs 5 or so."), text="It costs 5  or so. ", screen="It",
                                 confirm=False, unplaced=False, waiting=None, other_microphone="Yeti")
        self.assertEqual([piece.shown for piece in popup_session._shown(phrase) if piece.text.strip()],
                         [0.6, 1, 1, 1, 1])

    def test_another_microphone_is_named_until_there_are_words(self):
        phrase = SimpleNamespace(card=(), text="", screen="", confirm=False, unplaced=False, waiting=None,
                                 other_microphone="Yeti", released=False)
        self.assertEqual([piece.text for piece in popup_session._shown(phrase)], ["Listening: Yeti"])
        phrase.released = True
        self.assertEqual(popup_session._shown(phrase), ())

    def test_loudness(self):
        levels = [loudness(np.full(1600, volume, dtype=np.float32)) for volume in (0, 0.0005, 0.005, 0.03, 0.5)]
        self.assertEqual(levels, [0, 0, 1, 4, LOUDEST])
        self.assertEqual(loudness(np.zeros(0)), 0)

    def test_a_long_queue_keeps_the_oldest_and_the_newest(self):
        cards = [plain(str(number)) for number in range(6)]
        self.assertEqual(stack(cards, True).cards, (cards[0], *cards[3:]))
        self.assertEqual(stack(cards[:2], True).cards, tuple(cards[:2]))


if __name__ == "__main__":
    unittest.main()
