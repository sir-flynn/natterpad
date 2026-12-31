import unittest

from natterpad.trail import Ending, Move, Trail, opening, reopen, without_stop

# As in Whisper's own list of words: the commoner a word, the lower its number.
_WORDS = {"Ġkeyboard": 10, "ĠKeyboard": 20, "ĠLondon": 11, "Ġlondon": 21, "ĠMonday": 12, "Ġthe": 1, "ĠThe": 2,
          "Ġit": 3, "ĠIt": 4, "Ġa": 5, "ĠA": 6, "Ġnatter": 30}


class OpeningTest(unittest.TestCase):
    def test_only_ordinary_words_lose_their_capital(self):
        for text, expected in (("Keyboard lights.", "keyboard"), ("It's fine.", "it"), ("A toad.", "a"), ("The", "the"),
                               ("London is big.", ""), ("Monday.", ""), ("I think so.", ""), ("I'm here.", ""),
                               ("API keys.", ""), ("GitHub.", ""), ("Ulanzi.", ""), ("3 toads.", ""), ("", "")):
            with self.subTest(text):
                self.assertEqual(opening(text, (), _WORDS.get), expected)

    def test_the_users_names_keep_theirs(self):
        self.assertEqual(opening("Keyboard Cat says hi.", ("Keyboard Cat",), _WORDS.get), "")
        self.assertEqual(opening("Keyboard lights.", ("Keyboard Cat", "Key"), _WORDS.get), "keyboard")

    def test_reopen(self):
        self.assertEqual(reopen("It's fine. It is.", "it"), "it's fine. It is.")
        self.assertEqual(reopen("Was fine.", "it"), "Was fine.")
        self.assertEqual(reopen("Italy is big.", "it"), "Italy is big.")


class EndingTest(unittest.TestCase):
    """What is left to take back of " xx ", where the user's style left out a full stop."""

    def setUp(self):
        self.trail = Trail()
        self.trail.add("1", "See you at six xx ", 1.0)
        self.trail.end_with(Ending(" xx ", ". "))

    def test_taking_it_back(self):
        self.assertTrue(self.trail.unfinished)
        self.trail.take_back(self.trail.ending, 2.0)
        self.assertFalse(self.trail.unfinished)
        self.assertIsNone(self.trail.ending)

    def test_deleting_from_it(self):
        self.trail.follow(Move.BACKSPACE, 2.0)
        self.assertEqual(self.trail.ending, (" xx", ". "))
        self.trail.drop_word(3.0)
        self.assertEqual(self.trail.ending, (" ", ". "))
        self.trail.drop_word(4.0)
        self.assertIsNone(self.trail.ending, "a word of the message itself has gone")

    def test_only_with_the_cursor_right_after_it(self):
        self.trail.follow(Move.LEFT, 2.0)
        self.assertIsNone(self.trail.ending)
        self.trail.follow(Move.RIGHT, 3.0)
        self.trail.follow(Move.RIGHT, 4.0)
        self.assertEqual(self.trail.ending, (" xx ", ". "))

    def test_more_words_leave_it(self):
        self.trail.add("1", "Yes. ", 2.0)
        self.assertIsNone(self.trail.ending)

    def test_a_key_right_after_it_is_the_users(self):
        self.assertFalse(self.trail.holds("1", 1.05, 0.1))
        self.assertTrue(self.trail.holds("1", 1.03, 0.1))
        self.trail.add("1", "Yes. ", 1.0)
        self.assertTrue(self.trail.holds("1", 1.05, 0.1))


class CursorTest(unittest.TestCase):
    """What the trail knows after the dial: whether a sentence is open before the cursor, and goes on after it."""

    def after(self, text, moves):
        self.trail = Trail()
        self.trail.add("1", text, 1.0)
        for letter in moves:
            self.trail.follow({"l": Move.LEFT, "r": Move.RIGHT, "b": Move.BACKSPACE}[letter], 2.0)
        return self.trail.unfinished, self.trail.goes_on, self.trail.needs_space

    def test_where_the_next_phrase_lands(self):
        for text, moves, expected in (
                ("I agree with you. ", "", (False, False, False)),
                ("I agree with you. ", "l", (True, True, False)),
                ("I went to London. ", "l", (True, True, False)),  # a capital that is not a new sentence
                ("I agree. Of course. ", "ll", (False, False, False)),  # between two sentences
                ("I agree. Of course. ", "llbb", (True, False, True)),  # the first one was opened again
                ("I agree. Of course. ", "lllr", (True, True, True)),  # before the full stop of the first one
                ("I agree. Of course. ", "llr", (True, True, True)),
                ("I agree. ", "lr", (True, True, True)),
                ("I agree. ", "lrr", (False, False, False)),
                ("I agree. ", "lrrrr", (False, False, False)),
                ("I agree. scOS works. ", "ll", (False, False, False)),  # a sentence with a small first letter
                ('He said "stop it". ', "ll", (True, True, False)),
                ("Note: this works. ", "ll", (False, True, False)),  # it may go on with either kind of letter
                ("Note: This works. ", "ll", (False, False, False)),
                ("It cost £5 now. ", "ll", (True, True, False)),
                ("I don't agree. ", "lll", (True, True, False)),
                ("I agree. ", "b", (False, False, True)),
                ("I agree. ", "bb", (True, False, True)),
                ("I agree. ", "lll", (False, False, False))):  # further back than it remembers
            with self.subTest(text, moves=moves):
                self.assertEqual(self.after(text, moves), expected)

    def test_a_line_break_in_the_way_ends_the_trail(self):
        """Apps differ in what they delete there, and in where the cursor goes."""
        for change in (lambda trail: trail.drop_word(1.0), lambda trail: trail.follow(Move.LEFT, 1.0)):
            trail = Trail()
            trail.add("window", "Hi Jo,\n\n", 0.0)
            self.assertFalse(trail.unfinished)
            change(trail)
            self.assertTrue(trail.empty)
            self.assertIsNone(trail.window)

    def test_words_put_in_come_before_the_rest(self):
        self.after("I like toads. ", "l")
        self.trail.add("1", "green ", 3.0)
        self.assertTrue(self.trail.goes_on)
        self.trail.follow(Move.RIGHT, 4.0)
        self.assertEqual((self.trail.unfinished, self.trail.goes_on, self.trail.has_space), (True, True, True))

    def test_past_the_end_of_what_it_remembers(self):
        self.after("I agree. ", "lrr")
        self.assertEqual(self.trail.window, "1")
        self.trail.follow(Move.RIGHT, 3.0)
        self.assertIsNone(self.trail.window, "there may be other text there")

    def test_never_more_than_it_says_is_remembered(self):
        self.trail = Trail()
        for _ in range(20):
            self.trail.add("1", "some more words " * 20, 1.0)
            for _ in range(20):  # fewer words than it remembers, or it would start again
                self.trail.follow(Move.LEFT, 2.0)
            self.assertLessEqual(len(self.trail._text + self.trail._after), 400)
        self.trail.add("1", "new ", 3.0)
        self.assertTrue(self.trail._text.endswith("new "))
        self.assertTrue(self.trail.goes_on)

    def test_only_one_full_stop_goes(self):
        for text, expected in (("Here. ", "Here "), ("Here.", "Here"), ("Here? ", "Here? "), ("Well... ", "Well... "),
                               ("One. Two. ", "One. Two "), ("At 5 p.m. ", "At 5 p.m. "),
                               ("Version 1.5. ", "Version 1.5 "), ("In README.md. ", "In README.md "), ("", "")):
            self.assertEqual(without_stop(text), expected)


class TrailTest(unittest.TestCase):
    def test_where_a_sentence_ends(self):
        for text, unfinished in (("Hello there. ", False), ("Hello there", True), ("Hello, ", True),
                                 ("Really? ", False), ('He said "no." ', False), ("For example: ", False),
                                 ("Well... ", False), ("", False)):
            with self.subTest(text):
                trail = Trail()
                trail.add("1", text, 1.0)
                self.assertEqual(trail.unfinished, unfinished)

    def test_deleting_words(self):
        trail = Trail()
        trail.add("1", "It ends. ", 1.0)
        trail.add("1", "Here. ", 2.0)
        trail.drop_word(3.0)
        self.assertFalse(trail.unfinished)
        trail.drop_word(4.0)
        self.assertTrue(trail.unfinished)
        trail.drop_word(5.0)
        self.assertFalse(trail.unfinished)  # it can't tell what comes before

    def test_where_it_still_holds(self):
        trail = Trail()
        trail.add("1", "and ", 1.0)
        for window, activity, holds in (("1", 1.05, True), ("1", 1.5, False), ("1", None, False), ("2", 1.0, False)):
            with self.subTest(window=window, activity=activity):
                self.assertEqual(trail.holds(window, activity, 0.1), holds)
        trail.forget()
        self.assertFalse(trail.holds(None, 0.0, 0.1))

    def test_another_window_starts_afresh(self):
        trail = Trail()
        trail.add("1", "and ", 1.0)
        trail.add("2", "Done. ", 2.0)
        trail.drop_word(3.0)
        self.assertFalse(trail.unfinished)
