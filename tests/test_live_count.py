"""The words of a phrase that is still being said."""
import gc
import json
import sys
import tempfile
import threading
import unittest
import weakref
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
        timer = mock.patch.object(live_count.threading, "Timer")
        self.timer = timer.start()
        self.addCleanup(timer.stop)

    def words(self):
        """Of today, as the window shows them."""
        return with_live(load(self.saved), _NOW, self.path)["days"].get("2026-12-19", {}).get("typed", 0)

    def test_the_words_go_up_and_are_then_saved_once(self):
        shown = []
        self.live.update("phrase", "Send it", 1.0, 1.0)
        shown.append(self.words())
        self.live.update("phrase", "Send it to Sam.", 2.0, 2.0)
        shown.append(self.words())
        self.live.drop("phrase")
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        shown.append(self.words())
        self.assertEqual(shown, [2, 4, 4])

    def test_it_counts_like_a_saved_phrase(self):
        self.live.update("phrase", "Send it to Sam.", 2.0, 2.0)
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        self.assertEqual(json.loads(self.path.read_text())["phrases"][0]["characters"], 0,
                         "word after word, they would say too much")
        shown, saved = with_live(empty(), _NOW, self.path), load(self.saved)
        self.assertEqual(shown["days"]["2026-12-19"].pop("characters"), 20, "an estimate")
        del saved["days"]["2026-12-19"]["characters"], shown["pace"], shown["usual"]
        self.assertEqual(shown, saved)

    @unittest.skipIf(sys.platform == "win32", "Windows has no such modes")
    def test_nobody_else_can_read_it(self):
        self.live.update("phrase", "hello", 1.0, 1.0)
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_a_reset_deletes_it(self):
        self.live.update("phrase", "hello", 1.0, 1.0)
        reset(self.saved)
        self.assertEqual(self.words(), 0)
        self.assertFalse(self.path.exists())

    def test_a_phrase_can_begin_while_the_last_one_is_still_to_be_typed(self):
        self.live.update("first", "one two", 1.0, 1.0)
        self.live.update("second", "three", 1.0, 1.0)
        self.assertEqual(self.words(), 3)
        self.live.drop("first")
        self.assertEqual(self.words(), 1)

    def test_only_another_word_is_written_and_never_which(self):
        self.live.update("phrase", "secret", 1.2, 1.0)
        before = self.path.stat().st_ino, self.path.stat().st_mtime_ns
        self.live.update("phrase", "secret", 1.4, 1.0)
        self.assertEqual((self.path.stat().st_ino, self.path.stat().st_mtime_ns), before)
        self.assertNotIn("secret", self.path.read_text())
        self.assertEqual(set(json.loads(self.path.read_text())["phrases"][0]), set(COUNTS))

    def pace(self):
        return with_live(empty(), _NOW, self.path).get("pace")

    def end_reading_time(self, call=-1):
        _seconds, end, arguments = self.timer.call_args_list[call].args
        end(*arguments)

    def test_the_pace_goes_on_in_a_pause_and_stays_a_while_after_the_phrase(self):
        self.live.update("phrase", "one two three", 2.6, 1.9)
        self.assertEqual(self.pace(), (3, 2, [1, 2]))
        self.live.update("phrase", "one two three", 4.6, 1.9)
        self.assertEqual(self.pace(), (3, 4, [1, 2, 0, 0]))
        self.live.drop("phrase")
        self.assertEqual((self.words(), self.pace().words), (0, 3))
        self.end_reading_time()
        self.assertIsNone(self.pace())

    def test_the_end_of_an_older_pace_leaves_a_newer_one(self):
        self.live.update("first", "one two", 3.0, 2.5)
        self.live.drop("first")
        self.live.update("second", "one two three", 3.0, 1.9)
        self.end_reading_time()
        self.assertEqual(self.pace().words, 3)

    def test_the_end_of_an_older_phrase_leaves_the_one_that_is_being_said(self):
        self.live.update("first", "one two", 3.0, 2.5)
        self.live.update("second", "one two three", 3.0, 1.9)
        self.live.drop("first")
        self.timer.assert_not_called()
        self.live.update("second", "one two three four", 4.0, 2.9)
        self.assertEqual(self.pace().words, 4)

    def test_a_pace_ends_when_its_phrase_is_typed_after_the_next_one_began(self):
        self.live.update("first", "one two", 3.0, 2.5)
        self.live.update("second", "", 1.0, 0.0)
        self.live.drop("first")
        self.live.drop("second")
        self.end_reading_time()
        self.assertIsNone(self.pace())

    def test_the_last_pace_stays_until_there_is_a_new_one(self):
        self.live.update("first", "one two", 3.0, 2.5)
        self.live.drop("first")
        self.live.update("second", "hi", 1.0, 0.5)
        self.assertEqual(self.pace().words, 1)
        self.assertEqual(self.words(), 1)

    def test_no_recording_is_kept(self):
        class Phrase:
            pass
        for text in ("one two", ""):
            for counting in (True, False):
                phrase = Phrase()
                gone = weakref.ref(phrase)
                with mock.patch.object(live_count, "is_on", return_value=counting):
                    self.live.update(phrase, text, 3.0, 2.5)
                del phrase
                gc.collect()
                self.assertIsNone(gone())

    def test_the_time_saved_never_goes_down_while_somebody_talks(self):
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        self.live.update("phrase", "word " * 8, 4.0, 4.0)
        counts = with_live(load(self.saved), _NOW, self.path)["days"]["2026-12-19"]
        self.assertEqual(counts["characters"], 15 + 30, "as long as this person's words usually are")

    def test_the_usual_pace_is_without_this_phrase(self):
        self.live.update("phrase", "word " * 9, 3.0, 2.9)
        self.assertEqual(with_live(empty(), _NOW, self.path)["usual"], 0)
        record_phrase("Send it to Sam. ", 2.0, 4, 0, 0, path=self.saved, now=_NOW)
        self.assertEqual(with_live(load(self.saved), _NOW, self.path)["usual"], 120)

    def test_a_problem_with_the_pace_never_stops_a_phrase(self):
        with (mock.patch.object(live_count.PaceMeter, "note", side_effect=IndexError),
              self.assertLogs(live_count.log, "WARNING")):
            self.live.update("phrase", "hello", 1.0, 1.0)

    def test_a_phrase_without_words_does_not_keep_the_last_pace(self):
        self.live.update("first", "one two", 3.0, 2.5)
        self.live.drop("first")
        self.live.update("second", "", 3.0, 0.0)
        self.live.drop("second")
        self.end_reading_time()
        self.assertIsNone(self.pace())

    def test_a_reset_is_not_undone_by_the_end_of_the_pace(self):
        self.live.update("phrase", "one two", 3.0, 2.5)
        self.live.drop("phrase")
        reset(self.saved)
        self.end_reading_time()
        self.assertFalse(self.path.exists())

    def test_nothing_is_written_without_words_or_when_counting_is_off(self):
        self.live.update("phrase", "", 1.0, 1.0)
        self.live.drop("phrase")
        with mock.patch.object(live_count, "is_on", return_value=False):
            self.live.update("phrase", "hello", 1.0, 1.0)
        self.assertFalse(self.path.exists())

    def test_what_a_crash_left_is_cleared(self):
        self.live.update("phrase", "hello", 1.0, 1.0)
        LiveCount(self.path).clear()
        self.assertEqual(self.words(), 0)

    def test_a_damaged_file_and_an_unwritable_folder_are_survived(self):
        self.path.parent.mkdir()
        for text in ("{", "3", '[{"typed": 5}]', '{"phrases": [{"typed": 5}]}',
                     '{"phrases": [], "pace": [1, 1e999, []]}',
                     '{"phrases": [], "pace": ["x"]}', '{"phrases": [], "pace": [1, 2, []]}'):
            self.path.write_text(text)
            self.assertEqual(self.words(), 0, text)
        blocked = LiveCount(self.path / "below a file/talking.json")
        with self.assertLogs(live_count.log, "WARNING"):
            blocked.update("phrase", "hello", 1.0, 1.0)

    def say(self, text, settle, seconds=2):
        """Until the worker is done with a phrase, which settle then may still have to type."""
        samples = np.zeros(int(seconds * SAMPLE_RATE), dtype=np.float32)
        rec = SimpleNamespace(aborted=False, released=False, pressed_at=0.0, released_at=0.0, text="", screen="",
                              keypad=True, cuts=[], retyped=0, samples=lambda: samples, stop=lambda: None)

        def let_go(_seconds):
            rec.released, rec.text = True, text
        rec.wait = let_go
        session = mock.Mock(stale=lambda _rec: False, settle=settle)
        transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0), review=lambda _samples, _keypad: Review("", 0, 0))
        with mock.patch.object(worker, "record_phrase"):
            worker.stream_utterance(rec, session, transcriber, self.live, lambda _text, _timing: None, mock.Mock())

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
