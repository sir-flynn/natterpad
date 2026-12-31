"""Words that are said twice: on purpose, as a stutter, or as somebody's own habit."""
import os
import tempfile
import unittest
from unittest import mock

from natterpad import habits, open_questions, suggestions
from natterpad.cleanup import append_words
from natterpad.habits import Habits, said_twice
from natterpad.name_matcher import spell_names
from natterpad.names import add, load_names, remove
from natterpad.transcriber import phrase_from_words, select_new_words

_DAY = 24 * 3600


def _timed(text):
    return [(number * 0.35, number * 0.35 + 0.3, word) for number, word in enumerate(text.split())]


class SayingsCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        variables = dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name) | {"NATTERPAD_LEARN": "on"}
        patcher = mock.patch.dict(os.environ, variables)
        patcher.start()
        self.addCleanup(patcher.stop)

    def check(self, cases):
        for spoken, expected in cases.items():
            with self.subTest(spoken):
                self.assertEqual(phrase_from_words(_timed(spoken)), expected)


class RepeatTest(SayingsCase):
    def test_what_is_usually_meant_stays_for_everybody(self):
        self.check({"Hello, hello, are you free?": "Hello, hello, are you free?", "Hey hey Sam": "Hey hey Sam.",
                    "Bye, bye.": "Bye, bye.", "It was very, very good": "It was very, very good.",
                    "No, no, no, that's fine": "No, no, no, that's fine.", "Yes, yes.": "Yes, yes."})
        self.assertEqual(append_words("Hello,", "hello"), "Hello, hello")
        self.assertEqual(select_new_words(_timed("Hello, hello"), 0.0, 1.0, True)[0], "Hello, hello")

    def test_stutters_still_go(self):
        stutters = {"I I think the the plan is is so so good": "I think the plan is so good.",
                    "there's no no question": "There's no question.", "We can win win this": "We can win this.",
                    "Can can you send it to to me?": "Can you send it to me?"}
        self.check(stutters)
        add("Hello hello!")
        self.check(stutters)

    def test_a_model_that_is_stuck_doesnt_fill_the_screen(self):
        screen = ""
        for _ in range(50):
            screen = append_words(screen, "hello,")
        self.assertEqual(screen, "Hello, hello, hello,")
        self.assertEqual(append_words("Five five five", "five five"), "Five five five five five")
        self.assertEqual(append_words("No, no, no,", "nothing"), "No, no, no, nothing")


class OwnSayingTest(SayingsCase):
    def test_it_is_typed_as_listed_where_it_stands_alone(self):
        add("Hello hello!")
        self.check({"Hello, hello, are you free?": "Hello hello! Are you free?", "Hello hello": "Hello hello!",
                    "Hello, hello, scOS is up": "Hello hello! scOS is up.",
                    "Hello, hello, iPhone sales are up": "Hello hello! iPhone sales are up.",
                    "Hello, hello Sam": "Hello, hello Sam.",
                    "Hello, hello, Sam, are you free?": "Hello, hello, Sam, are you free?",
                    "Hello, hello, everyone.": "Hello, hello, everyone.",
                    "Hello, hello, I am here": "Hello hello! I am here.",
                    "Hello? Hello? Can you hear me?": "Hello? Hello? Can you hear me?",
                    "I said hello, hello, to him": "I said hello, hello, to him.",
                    "Hello, hello, hello!": "Hello, hello, hello!", "Hello.": "Hello."})
        remove("Hello hello")
        self.check({"Hello, hello.": "Hello, hello."})

    def test_other_ways_to_write_the_line(self):
        for line in ("Perfect, perfect!", "Perfect Perfect!", "perfect perfect"):
            add(line)
            typed = f"{line} Thanks." if line[-1] == "!" else "Perfect, perfect, thanks."
            self.check({"Perfect, perfect, thanks": typed})
            self.assertEqual(append_words("Perfect,", "perfect"), "Perfect, perfect")
        self.assertEqual([name for name in load_names() if "erfect" in name], ["perfect perfect"])

    def test_a_name_stays_a_name(self):
        add("Duran Duran")
        add("Hello hello")
        self.check({"I like duran duran": "I like Duran Duran."})
        self.assertEqual(spell_names("I said hello hello"), "I said hello hello")


class HabitTest(SayingsCase):
    def say(self, text, times=1, habit=None):
        habit = habit or Habits()
        for _ in range(times):
            habit.notice(said_twice(_timed(text)))
        return [one.name for one in suggestions.waiting()]

    def test_it_asks_after_three_phrases(self):
        self.assertEqual(self.say("Lovely, lovely, thanks", 2), [])
        self.assertEqual(self.say("Lovely, um, lovely, thanks", 3), ["Lovely lovely"])
        self.assertEqual(self.say("Hello, hello, are you free?", 7), ["Lovely lovely", "Hello hello!"])
        self.check({"Lovely, lovely.": "Lovely."})

    def test_a_stutter_is_never_asked_about(self):
        for text in ("I I think", "the the plan", "that that is", "and and so so", "um um",
                     "it's it's fine", "2 2", "a a"):
            self.assertEqual(said_twice(_timed(text)), frozenset(), text)
        self.assertEqual(said_twice(_timed("I said hello hello")), frozenset(), "it doesn't open the phrase")
        self.assertEqual(said_twice(_timed("yes, yes, very very good")), frozenset(), "both stay already")

    def test_two_sentences_are_no_repeat(self):
        for text in ("All good. Good job", "It is in production. Production is down", "Is it ready? Ready or not"):
            self.assertEqual(said_twice(_timed(text)), frozenset(), text)
        self.assertEqual(said_twice(_timed("Hello. Hello! How are you?")), {"Hello hello!"})

    def test_letters_with_accents_stay(self):
        self.assertEqual(said_twice(_timed("café café")), {"Café café"})

    def test_yes_and_no(self):
        self.say("Lovely lovely", 3)
        open_questions.answer(suggestions.waiting()[0].id, True)
        self.check({"Lovely, lovely.": "Lovely, lovely."})
        self.assertEqual(self.say("Lovely lovely", 3), [])
        self.say("Hello hello", 3)
        open_questions.answer(suggestions.waiting()[0].id, False)
        self.assertNotIn("Hello hello!", load_names())
        with mock.patch("natterpad.suggestions.time.time", return_value=suggestions.time.time() + 90 * _DAY):
            self.assertEqual(self.say("Hello hello", 3), [], "a no counts for ever")

    def test_nothing_is_counted_or_asked_while_it_is_off(self):
        habit = Habits()
        self.say("Lovely lovely", 2, habit)
        with mock.patch.dict(os.environ, NATTERPAD_LEARN="off"):
            self.say("Lovely lovely", 5, habit)
        self.assertEqual(self.say("Lovely lovely", 2, habit), [])

    def test_the_log_never_says_what_was_said(self):
        with mock.patch.object(habits, "suggest", side_effect=OSError("lovely")), self.assertLogs() as logs:
            self.say("Lovely lovely", 3)
        self.assertNotIn("ovely", " ".join(logs.output))


if __name__ == "__main__":
    unittest.main()
