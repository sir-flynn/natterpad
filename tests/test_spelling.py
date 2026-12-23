"""British and American spelling."""
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import spelling
from natterpad.config import SAMPLE_RATE
from natterpad.settings import SETTINGS
from natterpad.transcriber import Transcriber


class SpellingTest(unittest.TestCase):
    def spell(self, text, language="english", names=()):
        with mock.patch.object(spelling, "get", return_value=language), \
                mock.patch.object(spelling, "load_names", return_value=names):
            return spelling.respell(text)

    def check(self, pairs, **how):
        for text, wanted in pairs.items():
            with self.subTest(text):
                self.assertEqual(self.spell(text, **how), wanted)

    def test_british_is_the_default(self):
        self.assertEqual(SETTINGS["language"].default, "english")

    def test_british(self):
        self.check({
            "Organize the color-coded files.": "Organise the colour-coded files.",
            "My neighbor's favorite COLOR is gray, right?": "My neighbour's favourite COLOUR is grey, right?",
            "Yes. Center it, and analyze the theater.": "Yes. Centre it, and analyse the theatre.",
            "It was canceled while I was traveling.": "It was cancelled while I was travelling.",
            "Tokenize and containerize it.": "Tokenise and containerise it.",
        })

    def test_american(self):
        self.check({"Organise the colours in the centre.": "Organize the colors in the center.",
                    "A tyre and a cheque.": "A tire and a check."}, language="american")
        self.assertEqual(self.spell("Tokenize my favorite color.", "american"), "Tokenize my favorite color.")

    def test_words_that_can_mean_two_things_stay(self):
        for text in ("Check the program license and the story.", "I exercise, advise and resize the prize.",
                     "It is a prized citizen's size.", "The parking meters."):
            self.assertEqual(self.spell(text), text)

    def test_lengths(self):
        self.check({"It is 1.5 meters, or five meters.": "It is 1.5 metres, or five metres.",
                    "Twenty kilometers.": "Twenty kilometres."})

    def test_names_addresses_and_code_stay(self):
        for text in ("Ask the World Health Organization.", "Send it to me@color.com or color.org/gray.",
                     "Open color.js and my_color."):
            self.assertEqual(self.spell(text), text)
        ours = "We use color labs in color."
        self.assertEqual(self.spell(ours, names=("Color Labs",)), ours)

    def test_names_at_the_start_of_a_sentence_stay(self):
        for text in ("Gray called me.", "Labor Day is near.", "Belize is warm."):
            self.assertEqual(self.spell(text), text)
        self.check({"The sky is gray.": "The sky is grey.", "Color matters.": "Colour matters.",
                    "Theater. We went.": "Theatre. We went.", "“Favorite?” Blue.": "“Favourite?” Blue."})
        self.assertEqual(self.spell("We snowshoed.", "american"), "We snowshoed.")

    def test_the_word_before_it_decides(self):
        with mock.patch.object(spelling, "get", return_value="english"), \
                mock.patch.object(spelling, "load_names", return_value=()):
            self.assertEqual(spelling.respell("Organization said", "Health"), "Organization said")
            self.assertEqual(spelling.respell("meters away", "five"), "metres away")
        self.check({"New tires.": "New tyres.", "He tires easily.": "He tires easily."})

    def test_nothing_else_changes(self):
        for text in ("", "Two  spaces\nand a line. ", "“Yes,” they said… it's 10%!"):
            self.assertEqual(self.spell(text), text)

    def test_the_live_words_and_the_review_are_spelled_alike(self):
        words = [SimpleNamespace(start=number / 2, end=number / 2 + 0.5, word=word)
                 for number, word in enumerate((" Organize", " the", " colors."))]
        ranks = {"Ġorganize": 1, "ĠOrganize": 2}  # neither is common enough in British spelling to be in there
        model = mock.Mock(transcribe=lambda *_, **__: ([SimpleNamespace(words=words)], None),
                          hf_tokenizer=SimpleNamespace(token_to_id=ranks.get))
        sound = np.zeros(2 * SAMPLE_RATE, dtype=np.float32)
        voice = mock.Mock(mark=lambda _sentence, mark, *_: mark)
        for language, wanted in (("english", "Organise the colours."), ("american", "Organize the colors.")):
            with mock.patch.object(spelling, "get", return_value=language):
                transcriber = Transcriber(model, voice)
                self.assertEqual(transcriber.extend(sound, 0.0, True)[0], wanted)
                review = transcriber.review(sound)
            self.assertEqual(review.timing.said, 3)
            self.assertEqual((review.text, review.opening), (wanted, wanted.split()[0].lower()))

    def test_each_microphone_has_its_own_usual_voice(self):
        words = [SimpleNamespace(start=0.0, end=0.5, word=" Done.")]
        model = mock.Mock(transcribe=lambda *_, **__: ([SimpleNamespace(words=words)], None),
                          hf_tokenizer=SimpleNamespace(token_to_id=lambda _: None))
        keypad, other = (mock.Mock(mark=mock.Mock(return_value=mark)) for mark in ".!")
        transcriber = Transcriber(model, keypad, other)
        sound = np.zeros(SAMPLE_RATE, dtype=np.float32)
        self.assertEqual([transcriber.review(sound, used).text for used in (True, False)], ["Done.", "Done!"])


if __name__ == "__main__":
    unittest.main()
