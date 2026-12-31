"""Writing styles for phrases that a key on the keyboard starts, on a desktop that counts that key as activity too."""
import sys
import threading
import time
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.linux.talk_key_tally import Tally
from natterpad.styles import styles_file
from natterpad.trail import Move
from tests import test_message_ending

_SAM = "Type a message to Sam"


class Keyboard(test_message_ending.ChatScreen):
    """The desktop, which also tells what else was used, by the rule that is really used for it."""
    works = True

    def __init__(self):
        self.tally = None
        self.watched, self.questions = [], 0
        super().__init__()

    @property
    def activity(self):
        return self._activity

    @activity.setter
    def activity(self, at):
        self._activity = at
        if self.tally and at:
            self.tally.activity(at)

    def talk_key(self, times=1):
        """Pressed, repeated or let go."""
        for _ in range(times):
            if self.tally:
                self.tally.signal(int(time.monotonic() * 1000) / 1000)
            self.activity = time.monotonic()
            time.sleep(0.001)

    def watch(self, seconds):
        self.watched.append(seconds)
        self.tally = Tally(time.monotonic())
        self.tally.place(time.monotonic())
        self.tally.start_from(self.activity)

    def last_used(self):
        self.questions += 1
        return self.tally.last_other(self.activity) if self.tally else None


class KeyboardTest(test_message_ending.ChatCase):
    make_screen = Keyboard
    by_keyboard = True

    def setUp(self):
        super().setUp()
        self.screen.watched.clear()

    def other_input(self):
        return self.screen

    def utterance(self):
        rec = super().utterance()
        rec.by_keyboard, rec.keypad = self.by_keyboard, False
        return rec

    def press(self):
        if self.by_keyboard:
            self.screen.talk_key()
        self.session.press()
        return self.session._live[-1]

    def let_go(self):
        if self.by_keyboard:
            self.screen.talk_key()
        self.session.release()

    def start(self, meanwhile=lambda: None):
        rec = self.press()
        if self.by_keyboard:
            self.screen.talk_key(5)
        meanwhile()
        self.let_go()
        return rec

    def finish(self, rec, text):
        rec.opening = text.split()[0].lower()
        self.session.add_words(rec, text)
        self.assertTrue(self.settle(text, rec))

    def settle(self, reviewed, rec=None):
        typed = super().settle(reviewed, rec)
        time.sleep(0.05)  # nobody is quicker, and a key so soon after our own can't be told from it
        return typed

    def test_phrases_for_mum(self):
        self.say("See you at six.")
        self.expect("See you at six xx ")
        self.say("Bring the wine.", "Is that ok?")
        self.expect("See you at six. Bring the wine. Is that ok? xx ")
        self.assertEqual(self.screen.watched, [120.0] * 3)

    def test_phrases_for_a_friend(self):
        self.screen.box = _SAM
        self.say("See you at six.", "Bring the wine.", "Is that ok?")
        self.expect("See you at six. Bring the wine. Is that ok? ")

    def test_enter_or_send_before_the_talk_key(self):
        self.say("See you at six.")
        self.send()
        self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_or_send_while_the_talk_key_is_held(self):
        self.say("See you at six.")
        self.finish(self.start(self.send), "Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_or_send_right_after_the_talk_key(self):
        self.say("See you at six.")
        rec = self.start()
        self.screen.user_enter()
        self.finish(rec, "Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_enter_the_moment_the_words_appear(self):
        self.say("See you at six.")
        self.screen.user_enter()
        self.say("Bring the wine.")
        self.expect("Bring the wine xx ", ["See you at six xx "])

    def test_a_click_on_another_chat(self):
        self.say("See you at six.")
        time.sleep(0.06)
        self.screen.box, self.screen.windows["first"] = _SAM, "Half a draft"
        self.screen.activity = time.monotonic()
        self.say("Bring the wine.")
        self.expect("Half a draftBring the wine ")

    def test_quick_phrases(self):
        recs = [self.start() for _ in range(3)]
        for rec, text in zip(recs, ("See you at six.", "Bring the wine.", "Is that ok?")):
            rec.opening = text.split()[0].lower()
            self.session.add_words(rec, text)
            self.session.settle(rec, text, lambda: None)
            self.session.finish_job(rec)
        self.session.wait_until_typed(8)
        self.expect("See you at six. Bring the wine. Is that ok? xx ")

    def test_a_phrase_begun_while_the_last_is_still_typed(self):
        real, begun = self.screen.type, []

        def type_text(text):
            typed = real(text)
            if not begun and self.screen.windows["first"] == "See you":
                begun.append(self.press())
            return typed
        self.screen.type = type_text
        self.say("See you at six.")
        self.let_go()
        self.finish(begun[0], "Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_a_phrase_without_words_in_between(self):
        self.say("See you at six.")
        rec = self.start()
        self.session.revert(rec)
        self.session.finish_job(rec)
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_where_it_is_not_certain_the_ending_stays(self):
        """Such as after two minutes, or if the helper has died and started again."""
        self.say("See you at six.")
        self.screen.tally = None
        self.say("Bring the wine.")
        self.expect("See you at six xx Bring the wine xx ")

    def test_the_helper_dies_during_a_phrase(self):
        self.say("See you at six.")
        rec = self.start()
        self.screen.works = self.screen.tally = None
        self.finish(rec, "Bring the wine.")
        self.expect("See you at six xx Bring the wine. ")

    def test_cancel_on_a_vibe_key(self):
        self.say("See you at six.")
        self.session.cancel()
        self.session.cancel()
        self.say("Seven.")
        self.expect("See you at seven xx ")

    def test_the_dial_there_and_back(self):
        self.say("See you at six.")
        for move in (Move.LEFT, Move.RIGHT, Move.RIGHT):
            self.session.disturb(send=lambda: setattr(self.screen, "activity", time.monotonic()), move=move)
        self.say("Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_both_talk_keys_in_one_message(self):
        texts = "See you at six.", "Bring the wine.", "Is that ok?", "Yes."
        for text, self.by_keyboard in zip(texts, (False, True, False, True)):
            self.say(text)
        self.expect("See you at six. Bring the wine. Is that ok? Yes xx ")

    def test_a_vibe_key_asks_nothing_of_it(self):
        """So it does what it did before a key on the keyboard could be told from others."""
        self.by_keyboard = False
        self.say("See you at six.")
        self.screen.talk_key(2)
        self.say("Bring the wine.")
        self.expect("See you at six xx Bring the wine xx ")
        self.assertEqual(self.screen.questions, 0)

    def test_the_microphone_makes_no_difference(self):
        real = self.utterance

        def utterance():
            rec = real()
            rec.keypad = True
            return rec
        with mock.patch.object(self.session, "_start_recording", utterance):
            self.say("See you at six.", "Bring the wine.")
        self.expect("See you at six. Bring the wine xx ")

    def test_nothing_is_watched_without_a_style_for_the_app(self):
        for styles, title in (("", "(3) WhatsApp - Brave"), ("WhatsApp = no full stop\n", "Mum - Google Docs - Brave")):
            self.write(styles)
            self.screen.title = title
            self.say("See you.", "Bring the wine.")
        self.expect("See you. Bring the wine. " * 2)
        self.assertEqual(self.screen.watched, [])

    def test_nothing_is_watched_once_the_styles_are_gone(self):
        self.say("See you at six.")
        self.screen.watched.clear()
        styles_file().unlink()
        self.session.cancel()
        self.assertEqual(self.screen.watched, [])


if __name__ == "__main__":
    unittest.main()
