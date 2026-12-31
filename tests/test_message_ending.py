"""What reaches a chat, and what the user has sent there with their own Enter key, when they have writing styles."""
import os
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from natterpad import worker
from natterpad.config import SAMPLE_RATE
from natterpad.recording import Recording
from natterpad.styles import styles_file
from natterpad.trail import Move
from natterpad.transcriber import Review
from tests import test_popup

_STYLES = "WhatsApp = no full stop\nWhatsApp, Mum = no full stop, end with xx\n"
_MUM, _SAM = "Type a message to Mum", "Type a message to Sam"


class ChatScreen(test_popup.FakeScreen):
    """A chat in a browser, on a desktop that counts our own keys as activity too, as GNOME does."""

    def __init__(self):
        super().__init__()
        self.title, self.box = "(3) WhatsApp - Brave", _MUM
        self.asked = []
        self.on_look = None  # called with what is in the window, while the text box is being looked up
        self.sent = []
        self.activity = 0.0
        self.known = True  # whether the desktop tells when a key was used
        self.may_delete = {" xx ", "xx ", " "}

    def last_activity(self):
        return self.activity if self.known else None

    def place(self):
        self.asked.append("place")
        return "Brave Browser", self.title

    def text_box(self):
        self.asked.append("box")
        box = self.box
        if self.on_look:
            self.on_look(self.windows["first"])
        return box

    def type(self, text):
        typed = super().type(text)
        self.activity = time.monotonic()
        return typed

    def backspace(self, count):
        """Only the ending that the user's style added can go."""
        text = self.windows[self.focused]
        gone = text[len(text) - count:]
        if gone not in self.may_delete:
            raise AssertionError(f"{gone!r} should not be deleted")
        self.windows[self.focused] = text[:len(text) - count]
        self.activity = time.monotonic()

    def delete_word(self):
        super().delete_word()
        self.activity = time.monotonic()

    def enter(self):
        self.user_enter()
        return True

    def user_enter(self):
        self.sent.append(self.windows["first"])
        self.windows["first"] = ""
        self.activity = time.monotonic()


class ChatCase(test_popup.PopupCase):
    make_screen = ChatScreen

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.write(_STYLES)
        super().setUp()
        self.session.finish_job(self.rec)
        time.sleep(0.02)  # the first look for the phrase that was just begun
        self.screen.asked.clear()

    def write(self, text):
        styles_file().parent.mkdir(parents=True, exist_ok=True)
        styles_file().write_text(text)

    def say(self, *phrases):
        for text in phrases:
            self.dictate(text, text.split()[0].lower())

    def expect(self, text, sent=()):
        self.assertEqual(self.screen.windows["first"], text)
        self.assertEqual(self.screen.sent, list(sent))

    def send(self):
        """The user presses Enter on their keyboard, about as soon as anybody can."""
        time.sleep(0.06)
        self.screen.user_enter()

    def press_enter_when(self, text):
        """The user presses Enter during the first look at the text box that finds this in it."""
        def look(shown):
            if shown == text:
                self.screen.on_look = None
                self.screen.user_enter()
        self.screen.on_look = look


class MessageEndingTest(ChatCase):
    def test_phrases_for_mum(self):
        self.say("See you at six.")
        self.expect("See you at six xx ")
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")
        self.say("Is that ok?")
        self.expect("See you at six. Bring the wine. Is that ok? xx ")
        self.say("Yes.")
        self.expect("See you at six. Bring the wine. Is that ok? Yes xx ")

    def test_phrases_for_a_friend(self):
        self.screen.box = _SAM
        self.say("See you at six.")
        self.expect("See you at six ")
        self.say("Bring the wine.", "Is that ok?")
        self.expect("See you at six. Bring the wine. Is that ok? ")

    def test_enter_on_the_keyboard_then_a_new_message(self):
        self.say("See you at six.")
        self.send()
        self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])
        self.screen.box = _SAM
        self.send()
        self.say("See you at six.")
        self.send()
        self.say("Bring the wine.")
        self.assertEqual(self.screen.sent[2:], ["See you at six "])
        self.assertEqual(self.screen.windows["first"], "Bring the wine ")

    def test_enter_the_moment_the_words_appear(self):
        self.say("See you at six.")
        self.screen.user_enter()
        self.screen.activity = self.session._typed_at + 0.05  # our last key could have counted this late too
        self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_the_moment_the_words_appear_and_then_cancel(self):
        self.say("See you at six.")
        self.screen.user_enter()
        self.screen.activity = self.session._typed_at + 0.05
        self.session.cancel()
        self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_just_before_the_ending_is_taken_back(self):
        self.say("See you at six.")
        time.sleep(0.06)
        self.press_enter_when("See you at six xx ")
        rec = self.start()  # the first look, while the user speaks
        time.sleep(0.05)
        self.session.add_words(rec, "Bring the wine")
        self.settle("Bring the wine.", rec)
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_while_the_next_phrase_is_about_to_be_typed(self):
        self.say("See you at six.")
        with mock.patch.object(self.session._ending, "wake"):
            time.sleep(0.06)
            self.press_enter_when("See you at six xx ")
            self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_before_the_last_word(self):
        """The message is sent too early, as it would be without a style. What follows is still whole."""
        self.press_enter_when("See you at")
        self.say("See you at six.", "Bring the wine.")
        self.expect(" six. Bring the wine xx ", ["See you at"])

    def test_an_enter_that_was_held_back(self):
        rec = self.start()
        self.session.add_words(rec, "See you at six")
        self.session.confirm()
        self.settle("See you at six.", rec)
        self.expect("", ["See you at six xx "])
        with mock.patch.object(self.screen, "last_activity", return_value=0.0):  # had the desktop missed our Enter
            self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_the_chat_changes_while_typing(self):
        with mock.patch.object(self.session._ending, "wake"):
            self.screen.on_look = lambda shown: setattr(self.screen, "box", _SAM)
            self.say("See you at six.")
        self.expect("See you at six ")

    def test_a_click_on_another_chat_during_the_last_look(self):
        def look(shown):
            if shown == "See you at":
                self.screen.on_look, self.screen.box = None, _SAM
                self.screen.windows["first"] = ""
                time.sleep(0.06)
                self.screen.activity = time.monotonic()
        self.screen.on_look = look
        self.say("See you at six.")
        self.expect(" six ")

    def test_a_click_on_another_chat_while_an_ending_is_taken_back(self):
        for phrase in ("Yes.", "Yes please."):
            with self.subTest(phrase):
                self.screen.box = _MUM
                self.say("See you at six.")
                type_text = self.screen.type

                def click(text):
                    self.screen.type = type_text
                    typed = type_text(text)
                    self.screen.box, self.screen.windows["first"] = _SAM, ""
                    return typed
                self.screen.type = click
                self.say(phrase)
                self.assertNotIn("xx", self.screen.windows["first"])
                self.screen.user_enter()

    def test_another_window_while_an_ending_is_taken_back(self):
        self.say("See you at six.")

        def look(shown):
            if shown == "See you at six. ":
                self.screen.on_look = None
                self.screen.focused = "second"
        self.screen.on_look = look
        rec = self.start()
        rec.opening = "yes"
        self.session.add_words(rec, "Yes.")
        threading.Timer(0.5, setattr, (self.screen, "focused", "first")).start()
        self.assertTrue(self.settle("Yes.", rec))
        self.assertEqual(self.screen.windows["second"], "")
        self.assertIn("See you at six. Yes", self.screen.windows["first"])

    def test_our_own_keys_are_no_reason_to_wait(self):
        self.say("See you at six.")
        time.sleep(0.5)  # until the desktop is quiet
        with mock.patch.object(self.session, "_in_use", wraps=self.session._in_use) as in_use:
            answers, really = [], type(self.session)._in_use
            in_use.side_effect = lambda rec: answers.append(really(self.session, rec)) or answers[-1]
            self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")
        self.assertNotIn(True, answers)

    def test_one_word_that_carries_on(self):
        self.say("See you at six.", "Yes.")
        self.expect("See you at six. Yes xx ")

    def test_a_full_stop_for_one_person_only(self):
        self.write("WhatsApp = no full stop\nWhatsApp, Sam = full stop\n")
        self.say("See you at six.")
        self.expect("See you at six ")
        self.screen.box = _SAM
        self.send()
        self.say("See you at six.", "Bring the wine.")
        self.assertEqual(self.screen.windows["first"], "See you at six. Bring the wine. ")

    def test_the_ending_stays_if_the_chat_is_another_one(self):
        self.say("See you at six.")
        self.screen.box = _SAM  # though no key or mouse was used
        self.say("Bring the wine.")
        self.expect("See you at six xx Bring the wine ")

    def test_an_unsure_first_answer_means_no_ending(self):
        self.screen.box = ""
        self.screen.on_look = lambda shown: setattr(self.screen, "box", _MUM)
        with mock.patch.object(self.session._ending, "wake"):
            self.say("See you at six.")
        self.expect("See you at six ")
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_a_browser_is_woken_while_the_user_speaks(self):
        self.screen.box = ""
        self.screen.on_look = lambda shown: setattr(self.screen, "box", _MUM)
        rec = self.start()
        time.sleep(0.05)
        self.session.add_words(rec, "See you at six")
        self.settle("See you at six.", rec)
        self.expect("See you at six xx ")

    def test_a_group_and_an_unknown_box(self):
        for box in ("Type a message to group Mum", "", "Search or start a new chat"):
            with self.subTest(box):
                self.screen.box = box
                self.send()
                self.say("See you.")
                self.assertEqual(self.screen.windows["first"], "See you ")

    def test_another_website_is_left_alone(self):
        self.screen.title = "Mum - Google Docs - Brave"
        self.say("See you.", "Bring the wine.")
        self.expect("See you. Bring the wine. ")
        self.assertNotIn("box", self.screen.asked)

    def test_the_text_box_is_asked_for_only_if_a_person_has_a_style(self):
        self.write("WhatsApp = no full stop\n")
        self.say("See you.")
        self.expect("See you ")
        self.assertNotIn("box", self.screen.asked)

    def test_nothing_is_asked_without_styles(self):
        for remove in (lambda: self.write("# nothing\n"), styles_file().unlink):
            remove()
            time.sleep(0.05)
            self.screen.asked.clear()
            self.say("See you.", "Bring the wine.")
            self.assertEqual(self.screen.asked, [])
        self.expect("See you. Bring the wine. " * 2)

    def test_cancel_takes_the_ending_first(self):
        self.say("See you at six.")
        self.session.cancel()
        self.expect("See you at six ")
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_cancel_twice(self):
        self.say("See you at six.")
        self.session.cancel()
        self.session.cancel()
        self.expect("See you at ")
        self.say("Seven.")
        self.expect("See you at seven xx ")

    def test_cancel_after_a_question(self):
        self.say("Is that ok?")
        self.session.cancel()
        self.expect("Is that ok? ")
        self.say("Bring the wine.")
        self.expect("Is that ok? Bring the wine xx ")

    def test_cancel_for_a_friend(self):
        self.screen.box = _SAM
        self.say("See you at six.")
        self.session.cancel()
        self.say("Seven.")
        self.expect("See you at seven ")

    def test_cancel_in_a_phrase_that_is_not_typed_yet(self):
        rec = self.start()
        self.screen.focused = "second"
        self.session.add_words(rec, "Bring the wine now")
        self.session.settle(rec, "Bring the wine now.", lambda: None)
        self.session.finish_job(rec)
        self.session.cancel()
        self.screen.focused = "first"
        self.session.wait_until_typed(5)
        self.expect("Bring the wine xx ")

    def test_a_next_phrase_without_words_leaves_the_ending(self):
        self.say("See you at six.")
        rec = self.start()
        self.session.add_words(rec, "Um")
        self.session.revert(rec)
        self.session.finish_job(rec)
        time.sleep(0.5)
        self.expect("See you at six xx ")

    def test_with_another_microphone(self):
        with mock.patch.object(self.session, "_start_recording", lambda: SimpleNamespace(
                **{**vars(self.utterance()), "keypad": False, "other_microphone": "Headset"})):
            self.say("See you at six.", "Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_a_talk_key_that_looks_like_any_other(self):
        self.say("See you at six.")
        self.screen.asked.clear()
        rec = self.utterance()
        rec.by_keyboard, rec.opening = True, "bring"
        with mock.patch.object(self.session, "_start_recording", lambda: rec):
            self.start()
        self.session.add_words(rec, "Bring the wine")
        self.settle("Bring the wine.", rec)
        self.expect("See you at six xx Bring the wine. ")
        self.assertEqual(self.screen.asked, [])

    def test_a_key_in_between_keeps_what_is_there(self):
        self.say("See you.")
        self.session.disturb()
        self.say("Bring the wine.")
        self.expect("See you xx Bring the wine xx ")

    def test_a_phrase_in_the_middle_has_no_style(self):
        self.say("See you at six.")
        for _ in range(2):
            self.session.disturb(send=lambda: None, move=Move.LEFT)
        self.screen.windows["first"] = "See you at "  # and "six xx " is after the cursor
        self.say("About.")
        self.expect("See you at about ")

    def test_no_ending_if_the_desktop_stops_telling_about_activity(self):
        real = self.screen.type

        def type_text(text):
            typed = real(text)
            if self.screen.windows["first"].endswith("at"):
                self.screen.known, self.screen.box = False, _SAM
            return typed
        self.screen.type = type_text
        self.say("See you at six.")
        self.expect("See you at six ")

    def test_a_click_on_another_chat_at_any_moment_of_the_last_look(self):
        for moment in (0.002, 0.01, 0.025, 0.038):
            def look(shown, moment=moment):
                if shown == "See you at":
                    self.screen.on_look, self.screen.box = None, _SAM
                    time.sleep(moment)
                    self.screen.windows["first"] = ""
                    self.screen.activity = time.monotonic()
            with self.subTest(moment):
                self.screen.windows["first"], self.screen.box = "", _MUM
                self.session._trail.forget()
                time.sleep(0.35)  # until the last click is long enough ago
                self.screen.on_look = look
                self.say("See you at six.")
                self.assertEqual(self.screen.windows["first"], " six ")

    def test_a_chat_that_was_not_known_in_time(self):
        """No key or mouse was used, so it is still the same one."""
        for styles in (_STYLES, "WhatsApp, Mum = no full stop, end with xx\n"):
            with self.subTest(styles):
                self.write(styles)
                self.screen.windows["first"] = ""
                self.session._trail.forget()
                self.screen.box = _MUM
                self.say("See you at six.")
                self.screen.box = ""
                self.say("Bring the wine.")
                self.assertTrue(self.screen.windows["first"].startswith("See you at six. Bring the wine"))
                self.screen.box = _MUM
                self.say("Is that ok?")
                self.expect("See you at six. Bring the wine. Is that ok? xx ")

    def turn(self, move, clicks=1):
        for _ in range(clicks):
            self.session.disturb(send=lambda: setattr(self.screen, "activity", time.monotonic()), move=move)

    def test_the_dial_goes_further_than_is_known(self):
        self.say("See you at six.")
        self.turn(Move.LEFT, 6)
        self.turn(Move.BACKSPACE)
        self.screen.windows["first"] = ""  # and all of it is after the cursor
        self.say("Hello.", "Yes.")
        self.expect("Hello. Yes. ")

    def test_the_dial_after_the_mouse_or_by_a_letter(self):
        for use_mouse, move in ((True, Move.LEFT), (False, Move.LETTER)):
            with self.subTest(move):
                self.say("See you at six.")
                if use_mouse:
                    time.sleep(0.15)
                    self.screen.activity = time.monotonic()
                self.turn(move)
                self.screen.windows["first"] = "See you at "
                self.say("About.")
                self.expect("See you at About. ")
                self.session.disturb()  # such as Enter on the keypad
                self.screen.windows["first"] = ""
                self.say("Bring the wine.")
                self.expect("Bring the wine xx ")
                self.turn(move)
                time.sleep(0.15)
                self.send()  # and on the keyboard
                self.say("See you.")
                self.assertEqual(self.screen.windows["first"], "See you xx ")
                self.screen.sent.clear()
                self.session._trail.forget()
                self.screen.windows["first"] = ""

    def test_the_dial_asks_nothing_without_styles(self):
        self.write("")
        self.session._trail.forget()
        with mock.patch.object(self.screen, "window") as window:
            self.turn(Move.LETTER)
            self.turn(Move.LEFT)
        window.assert_not_called()

    def test_the_dial_there_and_back(self):
        self.say("See you at six.")
        for move in (Move.LEFT, Move.RIGHT, Move.RIGHT):
            self.session.disturb(send=lambda: None, move=move)
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_a_backspace_with_the_dial(self):
        self.say("See you at six.")
        self.screen.may_delete = {" xx"}
        self.session.disturb(send=lambda: self.screen.windows.update(first="See you at six xx"), move=Move.BACKSPACE)
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_old_endings_are_left_alone(self):
        self.say("See you at six.")
        with mock.patch("natterpad.popup_session._REMEMBER", -1.0):
            self.session._forget_old()
        self.say("Bring the wine.")
        self.expect("See you at six xx Bring the wine xx ")

    def test_nothing_changes_where_activity_is_unknown(self):
        self.screen.known = False
        self.say("See you.", "Bring the wine.")
        self.expect("See you. Bring the wine. ")
        self.assertEqual(self.screen.asked, [])

    def test_an_email_keeps_its_layout(self):
        self.write("Gmail = no full stop\nGmail, Mum = end with xx\n")
        self.screen.email, self.screen.title = True, "Inbox - sam@example.com - Gmail - Brave"
        self.say("Hi Jo, it is done. Kind regards, Sam.")
        self.expect("Hi Jo,\n\nIt is done.\n\nKind regards,\nSam ")

    def test_from_an_email_to_a_chat_while_typing(self):
        self.screen.email = self.screen.leaves_tab = True
        self.say("Hi Jo, it is done. Kind regards, Sam.")
        self.expect("Hi Jo,\nIt is done. Kind regards, Sam ")

    def test_the_stats_leave_the_ending_out(self):
        def open_source(feed):
            feed(bytes(4 * SAMPLE_RATE))
            return mock.Mock()

        counted, measure = threading.Event(), mock.Mock()
        transcriber = SimpleNamespace(extend=lambda _samples, _until, final: ("See you at six" if final else "", 0.0),
                                      review=lambda _samples, _keypad: Review("See you at six.", 4, 0))
        with mock.patch.object(self.session, "_start_recording", lambda: Recording(open_source)), \
                mock.patch.object(worker, "record_phrase", side_effect=lambda *_: counted.set()) as record:
            rec = self.start()
            worker.stream_utterance(rec, self.session, transcriber, mock.Mock(), measure, mock.Mock())
            self.session.finish_job(rec)
            self.assertTrue(counted.wait(5))
        self.expect("See you at six xx ")
        self.assertEqual((record.call_args[0][0], measure.call_args[0][0]), ("See you at six", "See you at six"))

    def test_only_what_was_said_is_counted(self):
        rec = Recording(lambda _feed: mock.Mock(), "")
        self.addCleanup(rec.abort)
        for screen, plain, said in (("See you at six. ", "", "See you at six. "),
                                    ("See you at six xx ", "See you at six. ", "See you at six"),
                                    ("Is that ok? xx ", "Is that ok? ", "Is that ok? "),
                                    ("See you at ", "See you at six. ", "See you at ")):
            rec.screen, rec.plain = screen, plain
            self.assertEqual(rec.said, said)


if __name__ == "__main__":
    unittest.main()
