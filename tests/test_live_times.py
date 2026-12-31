"""The words heard live, the corrected phrase, and live words without a correction have to agree on the times."""
import os
import queue
import random
import threading
import time
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy as np

from natterpad import worker
from natterpad.cleanup import append_words
from natterpad.clock_times import write_times
from natterpad.config import SAMPLE_RATE
from natterpad.dictation import Dictation
from natterpad.popup_session import PopupDictation

from tests.test_dictation import FakeDesktop
from tests.test_popup import FakeScreen

_BEFORE = ("tomorrow at|on Monday at|the 11th of December 2026 at|the meeting is at|the meeting starts at|remind me at|"
           "lunch at|the train leaves at|I'm free from|see you at|be there by|the price is|"
           "the code review is tomorrow at").split("|")
_NUMBERS = ("1849|0900|13.30|6.49 pm|2.30 p.m.|230 PM|0900 to 1030|9.30 to 10.30 am|1330 and ends at 1430|1330 then|"
            "1200 and it ends at 1300|1200 hours|1849,|1500.|eighteen hundred|1200 to").split("|")
_AFTER = ("and the port is open|for the code|to call Sam|to fifteen hundred|from Leeds|on my way|by the door|people|"
          "Market Street|is the PIN|is fine|to roughly 1500|and we had had a plan|"
          "King Road|the the price|it it is|and then|please|on Friday||").split("|")


def _phrases(count: int) -> list[str]:
    chance = random.Random(1849)
    return [" ".join(chance.choice(part) for _ in range(chance.randint(1, 3)) for part in (_BEFORE, _NUMBERS, _AFTER))
            for _ in range(count)]


def _heard(said: str) -> list[str]:
    screens = [""]
    for word in said.split():
        screens.append(append_words(screens[-1], word))
    return screens


def _recording() -> SimpleNamespace:
    return SimpleNamespace(other_microphone="", text="", fallback="", opening="", screen="", cuts=[], window="first",
                           unplaced=False, waiting=None, wait_reason=None, wait_began=0.0, disturbed=False, add_space=False,
                           confirm=False, cut_off=False, complete=False, away_at=0.0, started_at=0.0, typed_at=0.0,
                           retyped=0, ready_at=0.0, expires_at=0.0, card=(), style=None, plain="", said="",
                           by_keyboard=False, released=True, release=lambda: None, released_at=time.monotonic())


def _sessions() -> list[Dictation]:
    desktop, screen = FakeDesktop(), FakeScreen()
    return [Dictation(queue.Queue(), desktop, desktop, lambda: None, 10.0),
            PopupDictation(queue.Queue(), screen, screen, _recording, 10.0, screen)]


def _uncorrected(session: Dictation, said: str, cancel_after: set[int]) -> tuple[str, str]:
    """The words left on screen once some are cancelled, and what is typed for them without a correction."""
    rec, typed = _recording(), threading.Event()
    session._live.append(rec)
    for index, word in enumerate(said.split()):
        session.add_words(rec, word)
        if index in cancel_after:
            session.cancel()
    left = rec.text.strip()
    session.settle(rec, "", typed.set)
    return left, rec.text.strip()


class LiveTimesTest(unittest.TestCase):
    def setUp(self):
        self.choose("on")

    def choose(self, times: str) -> None:
        chosen = mock.patch.dict(os.environ, NATTERPAD_TIMES=times)
        chosen.start()
        self.addCleanup(chosen.stop)

    def test_live_and_corrected_times_agree(self):
        shown = 0
        for said in _phrases(400):
            with self.subTest(said):
                screens = _heard(said)
                times = [screen.count(":") for screen in screens]
                self.assertEqual(times, sorted(times), "no time is taken back")
                with mock.patch.dict(os.environ, NATTERPAD_TIMES="off"):
                    as_heard = _heard(said)[-1]
                self.assertEqual(write_times(screens[-1]), write_times(as_heard))
                shown += times[-1] > 0
        self.assertGreater(shown, 50)

    def test_a_later_amount_changes_nothing(self):
        for said in ("The meeting is at 1500 and the port is open", "Call me at 1849 for the code"):
            written = said.replace("1500", "15:00").replace("1849", "18:49")
            self.assertEqual(_heard(said)[-1], written)
            self.assertEqual(write_times(said), written)

    def test_a_repeat_stays_when_its_double_is_cancelled(self):
        for times in ("on", "off"):
            self.choose(times)
            for session in _sessions():
                with self.subTest(times=times, session=type(session).__name__):
                    self.assertEqual(_uncorrected(session, "we had had a plan", {2}), ("We had a plan",) * 2)

    def test_the_worker_with_correction_off(self):
        for session in _sessions():
            rec = _recording()
            rec.aborted, rec.pressed_at, rec.stop = False, 0.0, lambda: None
            rec.samples = lambda: np.zeros(SAMPLE_RATE, dtype=np.float32)
            session._live.append(rec)
            session.add_words(rec, "we had had")
            session.cancel()
            session.add_words(rec, "a plan tomorrow at 1849")
            transcriber = SimpleNamespace(extend=lambda *_: ("", 0.0))
            with mock.patch.object(worker, "is_on", return_value=False), self.assertLogs("natterpad.worker", "INFO"):
                worker.stream_utterance(rec, session, transcriber, mock.Mock(), mock.Mock(), mock.Mock())
            self.assertEqual(rec.text.strip(), "We had a plan tomorrow at 18:49")

    def test_the_time_at_the_end_needs_no_correction(self):
        for session in _sessions():
            self.assertEqual(_uncorrected(session, "see you tomorrow at 1849 no", {5}),
                             ("See you tomorrow at 1849", "See you tomorrow at 18:49"))

    def test_only_the_cancelled_words_go(self):
        chance = random.Random(649)
        for times in ("on", "off"):
            self.choose(times)
            for said in _phrases(25):
                cancel_after = {index for index in range(len(said.split())) if chance.random() < 0.2}
                for session in _sessions():
                    with self.subTest(said, times=times, cancel_after=cancel_after):
                        left, typed = _uncorrected(session, said, cancel_after)
                        self.assertEqual(typed, write_times(left))
                        self.assertEqual(len(typed.split()), len(left.split()) - left.count("eighteen hundred")
                                         + typed.count("eighteen hundred"))


if __name__ == "__main__":
    unittest.main()
