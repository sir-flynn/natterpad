"""On release, the live tail is transcribed only when the review will not replace it."""
import queue
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import worker
from natterpad.config import SAMPLE_RATE
from natterpad.dictation import Dictation
from natterpad.popup_session import PopupDictation
from natterpad.transcriber import Review

from tests.test_dictation import FakeDesktop
from tests.test_popup import FakeScreen


class FakeTranscriber:
    """Hears a live prefix, a tail on the final pass, and a review of the whole phrase."""

    def __init__(self, prefix="hello", tail="world", reviewed="Hello, world.", on_review=None):
        self.prefix = prefix
        self.tail = tail
        self.reviewed = reviewed
        self.on_review = on_review
        self.finals = []
        self.reviews = 0

    def extend(self, _samples, committed, final):
        self.finals.append(final)
        if final:
            return self.tail, 2.0
        if committed == 0.0:
            return self.prefix, 1.0
        return "", committed

    def review(self, _samples, _keypad=True):
        self.reviews += 1
        if self.on_review:
            self.on_review()
        spoken = len(self.reviewed.split()) if self.reviewed else 0
        return Review(self.reviewed, spoken, 0)


def _recording():
    samples = np.zeros(2 * SAMPLE_RATE, dtype=np.float32)
    rec = SimpleNamespace(
        aborted=False, released=False, pressed_at=0.0, released_at=0.0, text="", fallback="", opening="",
        screen="", cuts=[], window="first", unplaced=False, waiting=None, wait_reason=None, wait_began=0.0,
        disturbed=False, add_space=False, confirm=False, cut_off=False, complete=False, away_at=0.0,
        started_at=0.0, typed_at=0.0, retyped=0, ready_at=0.0, expires_at=0.0, card=(), keypad=True,
        other_microphone="", samples=lambda: samples, stop=lambda: None, newest=lambda _seconds: samples[:1600],
        release=lambda: None,
    )

    def wait(_seconds):
        rec.released = True
        rec.released_at = time.monotonic() - 1

    rec.wait = wait
    return rec


class WorkerReleaseTest(unittest.TestCase):
    def setUp(self):
        self.desktop = FakeDesktop()
        self.live = Dictation(queue.Queue(), self.desktop, self.desktop, lambda: None, 10.0)
        self.screen = FakeScreen()
        self.popup = PopupDictation(queue.Queue(), self.screen, self.screen, _recording, 10.0, self.screen)
        patch = mock.patch.object(worker, "record_phrase")
        patch.start()
        self.addCleanup(patch.stop)

    def run_phrase(self, session, transcriber, correction=True, rec=None):
        rec = rec or _recording()
        session._live.append(rec)
        with mock.patch.object(worker, "is_on", return_value=correction), self.assertLogs("natterpad.worker", "INFO"):
            worker.stream_utterance(rec, session, transcriber, mock.Mock(), lambda _text, _timing: None)
        if isinstance(session, PopupDictation):
            deadline = time.monotonic() + 2
            while rec.screen != rec.text and time.monotonic() < deadline:
                time.sleep(0.01)
        return rec

    def test_correction_skips_the_final_live_pass(self):
        transcriber = FakeTranscriber()
        rec = self.run_phrase(self.live, transcriber)
        self.assertEqual(transcriber.finals, [False])
        self.assertEqual(transcriber.reviews, 1)
        self.assertEqual(self.desktop.windows["first"], "Hello, world. ")
        self.assertEqual(rec.text, "Hello, world. ")

    def test_correction_off_still_runs_the_final_live_pass(self):
        transcriber = FakeTranscriber()
        rec = self.run_phrase(self.live, transcriber, correction=False)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(transcriber.reviews, 0)
        self.assertEqual(self.desktop.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_an_empty_review_still_hears_the_tail(self):
        transcriber = FakeTranscriber(reviewed="")
        rec = self.run_phrase(self.live, transcriber)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.desktop.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_a_disturbed_live_phrase_still_hears_the_tail(self):
        rec = _recording()

        def disturb():
            rec.disturbed = True

        transcriber = FakeTranscriber(on_review=disturb)
        self.run_phrase(self.live, transcriber, rec=rec)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.desktop.windows["first"], "Hello world")
        self.assertEqual(rec.text, "Hello world")

    def test_keyboard_or_mouse_still_hears_the_tail(self):
        def touch():
            self.desktop.activity = time.monotonic() + 1

        transcriber = FakeTranscriber(on_review=touch)
        rec = self.run_phrase(self.live, transcriber)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.desktop.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_a_late_review_still_hears_the_tail(self):
        rec = _recording()

        def late():
            rec.released_at -= 60

        transcriber = FakeTranscriber(on_review=late)
        with self.assertLogs("natterpad", "WARNING"):
            self.run_phrase(self.live, transcriber, rec=rec)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.desktop.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_cancelled_words_still_hear_the_tail_before_the_review(self):
        rec = _recording()
        transcriber = FakeTranscriber(prefix="send it now", tail="please", reviewed="Send it now, please.")

        original = transcriber.extend

        def extend(samples, committed, final):
            text, watermark = original(samples, committed, final)
            if not final and text:
                self.live.add_words(rec, text)
                self.live.cancel()
                return "", watermark
            return text, watermark

        transcriber.extend = extend
        self.live._live.append(rec)
        with mock.patch.object(worker, "is_on", return_value=True), self.assertLogs("natterpad.worker", "INFO"):
            worker.stream_utterance(rec, self.live, transcriber, mock.Mock(), lambda _text, _timing: None)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.desktop.windows["first"], "Send it please. ")

    def test_the_popup_skips_the_final_live_pass_when_the_review_stands(self):
        transcriber = FakeTranscriber()
        rec = self.run_phrase(self.popup, transcriber)
        self.assertEqual(transcriber.finals, [False])
        self.assertEqual(self.screen.windows["first"], "Hello, world. ")
        self.assertEqual(rec.text, "Hello, world. ")

    def test_the_popup_still_uses_the_review_after_another_key(self):
        rec = _recording()

        def disturb():
            rec.disturbed = True

        transcriber = FakeTranscriber(on_review=disturb)
        self.run_phrase(self.popup, transcriber, rec=rec)
        self.assertEqual(transcriber.finals, [False])
        self.assertEqual(self.screen.windows["first"], "Hello, world. ")

    def test_a_late_popup_review_still_hears_the_tail(self):
        rec = _recording()

        def late():
            rec.released_at -= 60

        transcriber = FakeTranscriber(on_review=late)
        with self.assertLogs("natterpad", "WARNING"):
            self.run_phrase(self.popup, transcriber, rec=rec)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.screen.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_an_empty_popup_review_still_hears_the_tail(self):
        transcriber = FakeTranscriber(reviewed="")
        rec = self.run_phrase(self.popup, transcriber)
        self.assertEqual(transcriber.finals, [False, True])
        self.assertEqual(self.screen.windows["first"], "Hello world ")
        self.assertEqual(rec.text, "Hello world ")

    def test_live_and_popup_disagree_on_when_the_review_is_kept(self):
        rec = _recording()
        rec.released_at = time.monotonic()
        rec.typed_at = time.monotonic()
        self.assertFalse(self.live.keeps_live_text(rec))
        self.assertFalse(self.popup.keeps_live_text(rec))
        rec.disturbed = True
        self.assertTrue(self.live.keeps_live_text(rec))
        self.assertFalse(self.popup.keeps_live_text(rec))
        rec.disturbed = False
        rec.released_at -= 60
        self.assertTrue(self.live.keeps_live_text(rec))
        self.assertTrue(self.popup.keeps_live_text(rec))


if __name__ == "__main__":
    unittest.main()
