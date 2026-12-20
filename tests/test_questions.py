import time
import unittest

from natterpad.questions import is_question


class QuestionsTest(unittest.TestCase):
    def test_questions(self):
        for sentence in ("Can you check the log", "So what is it for", "Okay, can we tidy up", "How many are there",
                         "Is the window open", "Do you know", "Why don't we wait", "What else could we do",
                         "Please can you find out", "If it's done, can you push it", "It works, doesn't it",
                         "Should I restart it", "Have you seen it", "So is it ready", "So can you stop",
                         "Is that the one", "Were you there", "How long will it take", "What is that",
                         "And is the build done", "Don't you want it", "Who is the owner"):
            with self.subTest(sentence):
                self.assertTrue(is_question(sentence))

    def test_other_sentences(self):
        for sentence in ("When you're ready, send it", "What I mean is that it's small", "I wonder if it broke",
                         "Do it now", "Do that again", "Do the tests first", "Have this ready by Monday",
                         "When I have this video, loop it", "Had I known, I would have waited", "Will has the keys",
                         "Should you need me, call", "Whatever you do, do it well", "I know what it is",
                         "You can do that", "It doesn't work", "Canals are long",
                         "Should it rain, take a coat", "Should we lose, we go home",
                         "Should the build fail, revert it", "Were it not for you, I'd be lost", "So do I",
                         "So is the other one", "Now is the time", "Don't you dare", "Which is the reason",
                         "I tried, did it twice, and left", "What happened is the test failed",
                         "What matters is that it works", ""):
            with self.subTest(sentence):
                self.assertFalse(is_question(sentence))

    def test_a_long_run_of_small_words_is_quick(self):
        began = time.monotonic()
        self.assertFalse(is_question("yeah, no, " * 4000))
        self.assertLess(time.monotonic() - began, 1)
