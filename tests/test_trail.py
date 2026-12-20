import unittest

from natterpad.trail import Trail, opening, reopen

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
