"""The words of a phrase that is still being said."""
import json
import sys
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import live_count, worker
from natterpad.config import SAMPLE_RATE
from natterpad.live_count import LiveCount, with_live
from natterpad.stats import COUNTS, empty, load, record_phrase, reset
from natterpad.transcriber import Review

_NOW = datetime(2026, 12, 19, 14, 30)


class LiveCountTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.saved = Path(folder.name, "state/talking.json"), Path(folder.name, "state/stats.json")
        self.live = LiveCount(self.path)

    def words(self):
        """Of today, as the window shows them."""
        return with_live(load(self.saved), _NOW, self.path)["days"].get("2026-12-19", {}).get("typed", 0)

    def test_the_words_go_up_and_are_then_saved_once(self):
        shown = []
        self.live.update("phrase", "Send it", 1.0)
        shown.append(self.words())
        self.live.update("phrase", "Send it to Sam.", 2.0)
        shown.append(self.words())
        self.live.drop("phrase")
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        shown.append(self.words())
        self.assertEqual(shown, [2, 4, 4])

    def test_it_counts_like_a_saved_phrase(self):
        self.live.update("phrase", "Send it to Sam.", 2.0)
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        shown, saved = with_live(empty(), _NOW, self.path), load(self.saved)
        self.assertEqual(shown["days"]["2026-12-19"].pop("characters"), 0, "word after word, they would say too much")
        del saved["days"]["2026-12-19"]["characters"]
        self.assertEqual(shown, saved)

    @unittest.skipIf(sys.platform == "win32", "Windows has no such modes")
    def test_nobody_else_can_read_it(self):
        self.live.update("phrase", "hello", 1.0)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_a_reset_deletes_it(self):
        self.live.update("phrase", "hello", 1.0)
        reset(self.saved)
        self.assertEqual(self.words(), 0)
        self.assertFalse(self.path.exists())

    def test_a_phrase_can_begin_while_the_last_one_is_still_to_be_typed(self):
        self.live.update("first", "one two", 1.0)
        self.live.update("second", "three", 1.0)
        self.assertEqual(self.words(), 3)
        self.live.drop("first")
        self.assertEqual(self.words(), 1)

    def test_only_another_word_is_written_and_never_which(self):
        self.live.update("phrase", "secret", 1.0)
        before = self.path.stat().st_ino, self.path.stat().st_mtime_ns
        self.live.update("phrase", "secret", 9.0)
        self.assertEqual((self.path.stat().st_ino, self.path.stat().st_mtime_ns), before)
        self.assertNotIn("secret", self.path.read_text())
        self.assertEqual(set(json.loads(self.path.read_text())[0]), set(COUNTS))

    def test_nothing_is_written_without_words_or_when_counting_is_off(self):
        self.live.update("phrase", "", 1.0)
        self.live.drop("phrase")
        with mock.patch.object(live_count, "is_on", return_value=False):
            self.live.update("phrase", "hello", 1.0)
        self.assertFalse(self.path.exists())

    def test_what_a_crash_left_is_cleared(self):
        self.live.update("phrase", "hello", 1.0)
        LiveCount(self.path).clear()
        self.assertEqual(self.words(), 0)

    def test_a_damaged_file_and_an_unwritable_folder_are_survived(self):
        self.path.parent.mkdir()
        for text in ("{", "3", '[{"typed": 5}]', '["x"]'):
            self.path.write_text(text)
            self.assertEqual(self.words(), 0, text)
        blocked = LiveCount(self.path / "below a file/talking.json")
        with self.assertLogs(live_count.log, "WARNING"):
            blocked.update("phrase", "hello", 1.0)

    def say(self, text, settle, seconds=2):
        """Until the worker is done with a phrase, which settle then may still have to type."""
        samples = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        rec = SimpleNamespace(aborted=False, released=False, pressed_at=0.0, released_at=0.0, text="", screen="",
                              retyped=0, samples=lambda: samples, stop=lambda: None)

        def let_go(_seconds):
            rec.released, rec.text = True, text
        rec.wait = let_go
        session = mock.Mock(stale=lambda _rec: False, settle=settle)
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples: Review("", 0, 0))
        with mock.patch.object(worker, "record_phrase"):
            worker.stream_utterance(rec, session, transcriber, self.live)

    def test_every_end_of_a_phrase_takes_it_out(self):
        typed = threading.Event()
        later = []
        self.say("typed at once", lambda _rec, _text, on_typed: (on_typed(), typed.set()))
        self.assertTrue(typed.is_set())
        self.assertEqual(self.words(), 0)

        self.say("typed later", lambda _rec, _text, on_typed: later.append(on_typed))
        self.assertEqual(self.words(), 2, "until it is typed")
        later[0]()
        self.assertEqual(self.words(), 0)

        self.say("every word cancelled", lambda rec, _text, _on_typed: setattr(rec, "text", ""))
        self.assertEqual(self.words(), 0)

        self.say("too short", None, seconds=0.1)
        self.assertEqual(self.words(), 0)


if __name__ == "__main__":
    unittest.main()
