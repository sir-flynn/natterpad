"""Run with: uv run python -m unittest discover tests"""
import queue
import time
import unittest
from types import SimpleNamespace
from unittest import mock

from vibekey.__main__ import Dictation
from vibekey.cleanup import append_words, spell_names
from vibekey.config import RESUME_DELAY
from vibekey.transcriber import phrase_from_words, select_new_words


class FakeTyper:
    def __init__(self):
        self.window = ""
        self.deleted = 0

    def type(self, text):
        self.window += text

    def backspace(self, count):
        self.deleted += count
        self.window = self.window[:len(self.window) - count]

    def delete_word(self):
        self.window = self.window.rstrip().rpartition(" ")[0]
        self.window += " " if self.window else ""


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
        self.typer = FakeTyper()
        self.session = Dictation(queue.Queue(), self.typer)
        self.rec = self.utterance()

    def utterance(self):
        rec = SimpleNamespace(screen="", cuts=[], window=None, disturbed=False, away_at=0.0, released_at=0.0)
        self.session._live.append(rec)
        return rec

    def test_only_the_changed_tail_is_retyped(self):
        self.session.type_owned(self.rec, "I went home then slept")
        self.session.settle(self.rec, "I went home then, slept.")
        self.assertEqual(self.typer.window, "I went home then, slept. ")
        self.assertEqual(self.typer.deleted, len(" slept"))

    def test_unchanged_or_empty_review_deletes_nothing(self):
        for reviewed in ("Hello there.", ""):
            rec = self.utterance()
            self.session.type_owned(rec, "Hello there.")
            self.session.settle(rec, reviewed)
            self.session.finish_job(rec)
        self.assertEqual(self.typer.window, "Hello there. Hello there. ")
        self.assertEqual(self.typer.deleted, 0)

    def test_cancelled_word_stays_deleted(self):
        self.session.type_owned(self.rec, "Send it now")
        self.session.cancel()
        self.session.settle(self.rec, "Send it, now.")
        self.assertEqual(self.typer.window, "Send it, ")

    def test_cancelled_word_is_found_mid_phrase(self):
        self.session.type_owned(self.rec, "Send it to old John")
        self.session.cancel()
        self.session.cancel()
        self.session.type_owned(self.rec, "Jane today")
        self.session.settle(self.rec, "Send it to old John, Jane today.")
        self.assertEqual(self.typer.window, "Send it to Jane today. ")

    def test_revert_leaves_earlier_text(self):
        self.session.type_owned(self.rec, "One")
        self.session.settle(self.rec, "One.")
        self.session.finish_job(self.rec)
        rec = self.utterance()
        self.session.type_owned(rec, "oops")
        self.session.revert(rec)
        self.assertEqual(self.typer.window, "One. ")

    def test_other_key_stops_the_review_edit(self):
        self.session.type_owned(self.rec, "Run the tests")
        self.session.disturb()
        self.session.settle(self.rec, "Run the test.")
        self.session.type_owned(self.rec, "now")
        self.assertEqual(self.typer.window, "Run the tests now")
        self.assertEqual(self.typer.deleted, 0)

    def focus(self, *windows):
        """Report these windows in turn, then keep reporting the last one."""
        seen = list(windows)
        patcher = mock.patch("vibekey.__main__.focused_window",
                             side_effect=lambda: seen.pop(0) if len(seen) > 1 else seen[0])
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nothing_reaches_another_window(self):
        self.session.type_owned(self.rec, "Run the tests")
        self.rec.window = "first"
        self.focus("second")
        self.assertFalse(self.session.type_owned(self.rec, "now"))
        self.session.disturb()
        self.session.settle(self.rec, "Run the test now.")
        self.session.revert(self.rec)
        self.assertEqual(self.typer.window, "Run the tests")
        self.assertFalse(self.rec.disturbed)

    def test_phrase_finishes_when_its_window_returns(self):
        self.session.type_owned(self.rec, "Run the tests")
        self.rec.window = "first"
        self.focus("second", "", "first")
        started = self.rec.released_at = time.monotonic()
        self.assertTrue(self.session.wait_until_back(self.rec))
        self.assertGreaterEqual(time.monotonic() - started, RESUME_DELAY)
        self.session.settle(self.rec, "Run the test now.")
        self.assertEqual(self.typer.window, "Run the test now. ")

    def test_new_phrase_elsewhere_gives_up_on_the_old_one(self):
        self.rec.window = "first"
        self.focus("second")
        self.utterance()
        self.assertFalse(self.session.wait_until_back(self.rec))

    def test_late_review_only_adds_the_space(self):
        self.session.type_owned(self.rec, "Run the tests")
        self.rec.released_at = time.monotonic() - 60
        self.session.settle(self.rec, "Run the test.")
        self.assertEqual(self.typer.window, "Run the tests ")
        late = self.utterance()
        late.released_at = self.rec.released_at
        self.session.settle(late, "Nothing was typed live.")
        self.assertEqual(self.typer.window, "Run the tests ")

    def test_name_split_between_updates(self):
        self.session.type_owned(self.rec, "Open What's")
        self.session.type_owned(self.rec, "app now")
        self.assertEqual(self.typer.window, "Open WhatsApp now")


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
