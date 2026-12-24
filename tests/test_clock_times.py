"""Which numbers become times, and which stay as they were heard."""
import os
import re
import time
import unittest
from pathlib import Path
from unittest import mock

from natterpad import clock_times
from natterpad.cleanup import append_words
from natterpad.clock_times import write_times
from natterpad.transcriber import phrase_from_words

from tests.number_traps import NUMBERS, REPORTED, lines

_TIMES = {
    # as the speech models wrote them
    "The 11th of December 2026 at 1849.": "The 11th of December 2026 at 18:49.",
    "The 11th of December, 2026 at 18.49.": "The 11th of December, 2026 at 18:49.",
    "Let's meet on the 11th of December, 2026 at 1849, please.":
        "Let's meet on the 11th of December, 2026 at 18:49, please.",
    "Let's meet tomorrow at 18.49.": "Let's meet tomorrow at 18:49.",
    "Let's meet on Friday at 18.49.": "Let's meet on Friday at 18:49.",
    "I'll call him tomorrow at 9.30.": "I'll call him tomorrow at 9:30.",
    "The meeting is at 18.49 tomorrow.": "The meeting is at 18:49 tomorrow.",
    "Call me tomorrow at 1800.": "Call me tomorrow at 18:00.",
    "Call me tomorrow at eighteen hundred.": "Call me tomorrow at 18:00.",
    "The train leaves at 09.15 on Friday.": "The train leaves at 09:15 on Friday.",
    "See you at 6.49pm.": "See you at 6:49pm.",
    "See you at 649 p.m.": "See you at 6:49 p.m.",
    "We close after 6.49 pm.": "We close after 6:49 pm.",
    "Wake me at 7.15am.": "Wake me at 7:15am.",
    "On December the 3rd at 1620.": "On December the 3rd at 16:20.",
    "Set the meeting for 13.15 on Thursday.": "Set the meeting for 13:15 on Thursday.",
    "The flight lands at 23.55.": "The flight lands at 23:55.",
    "Schedule it for the 3rd of March at 9.30.": "Schedule it for the 3rd of March at 9:30.",
    # other ways to say it
    "tomorrow at 1849": "tomorrow at 18:49",
    "Let's catch up tomorrow at 1849, OK?": "Let's catch up tomorrow at 18:49, OK?",
    "On 11 December 2026 at 18.49 we start.": "On 11 December 2026 at 18:49 we start.",
    "On Friday the 11th at 2030 with Sam": "On Friday the 11th at 20:30 with Sam",
    "Tomorrow at 1849 hours.": "Tomorrow at 18:49 hours.",
    "Tomorrow morning at 0900 and then lunch.": "Tomorrow morning at 09:00 and then lunch.",
    "The meeting is from 0900 to 1730 tomorrow.": "The meeting is from 09:00 to 17:30 tomorrow.",
    "I'm free from 1000 to 1130.": "I'm free from 10:00 to 11:30.",
    "From 9.30 to 1030 a.m. I'm out.": "From 9:30 to 10:30 a.m. I'm out.",
    "Remind me at 1849.": "Remind me at 18:49.",
    "Lunch at 1230?": "Lunch at 12:30?",
    "Be there by 1430.": "Be there by 14:30.",
    "On December 3 10.30 am is fine.": "On December 3 10:30 am is fine.",
    "The meeting is at 1500 and the port is open.": "The meeting is at 15:00 and the port is open.",
    "Remind me tomorrow at 0900 to call Sam.": "Remind me tomorrow at 09:00 to call Sam.",
    "The train leaves at 0900 to Leeds.": "The train leaves at 09:00 to Leeds.",
    "The train arrives at 10.15 from Leeds.": "The train arrives at 10:15 from Leeds.",
    "Call me tomorrow at 0900 on my phone.": "Call me tomorrow at 09:00 on my phone.",
    "Meet me at 1500 by the door.": "Meet me at 15:00 by the door.",
    "The meeting starts at 1330 and ends at 1430.": "The meeting starts at 13:30 and ends at 14:30.",
    "The meeting starts tomorrow at 1330, and then it ends at 1430.":
        "The meeting starts tomorrow at 13:30, and then it ends at 14:30.",
    "Tomorrow at 1849 is fine.": "Tomorrow at 18:49 is fine.",
    "The code review is tomorrow at 1500.": "The code review is tomorrow at 15:00.",
    "The budget meeting is tomorrow at 1500.": "The budget meeting is tomorrow at 15:00.",
    "See you at 6.49 pm in the bar.": "See you at 6:49 pm in the bar.",
    "the 11th December , 2026": "the 11th December, 2026",
}
# These are times, but nothing right beside the number says so.
_LEFT_AS_HEARD = """
It runs from 0900 to 1730.
From 0900 to 1730 tomorrow.
Tomorrow between 1400 and 1515.
It's open until 2200 hours.
Be back by 1430 today.
Restart it at 11.05 tonight.
Deploy at 1500 tomorrow.
Yesterday at 18.49.
Give the morphine tonight at 10.50.
Upgrade Python tomorrow at 3.12.
It closed on Friday at 18.49.
The price is tomorrow at 18.49.
Tomorrow at 1400 or 1500.
It happened around 10.20 this morning.
The meeting with the team is at 1500.
The meeting is at 18:49 tomorrow.
See you at half past six.
The meeting starts at 1330 and ends late.
The meeting starts at 1330 and ends at 1430 people.
Yesterday at 1200 to 1500.
Yesterday at 1200 to fifteen hundred.
Yesterday at 1200 to about 1500.
Yesterday at 1200 to roughly 1500.
Yesterday at 1200 to just under 1500.
Yesterday at 1200 to more than 1500.
Yesterday at 1200 to some 1500.
Yesterday at 1200 to up to 1500.
Tomorrow at 1849 is the PIN.
Tomorrow at 1849 is my code.
The code for the review tomorrow at 1500.
The review code tomorrow at 1500.
The codes tomorrow at 1500.
Yesterday at 1200 to the dollar.
On Tuesday at 1200 to date.
On Monday at 1849 from Asia.
Yesterday at 1200 by the pump.
At 230 PM Johnson spoke.
At 200 pm tablets are given.
""".strip().splitlines()


def _live(said: str) -> list[str]:
    """What is on screen after each word."""
    screens = [""]
    for word in said.split():
        screens.append(append_words(screens[-1], word))
    return screens


class ClockTimesTest(unittest.TestCase):
    def setUp(self):
        chosen = mock.patch.dict(os.environ, NATTERPAD_TIMES="on")
        chosen.start()
        self.addCleanup(chosen.stop)

    def test_times(self):
        for heard, written in _TIMES.items():
            with self.subTest(heard):
                self.assertEqual(write_times(heard), written)
                self.assertEqual(write_times(written), written)

    def test_other_numbers_stay(self):
        for text in (*lines(REPORTED), *lines(NUMBERS), *_LEFT_AS_HEARD):
            with self.subTest(text):
                self.assertEqual(write_times(text), text)
                self.assertEqual(_live(text)[-1].split(), append_words("", text).split())

    def test_nothing_in_the_project_changes(self):
        """Its readme and tests hold many versions, amounts, keys and years."""
        folder = Path(__file__).parent
        for path in (folder.parent / "README.md", *folder.glob("test_*.py")):
            if path.name not in (Path(__file__).name, "test_live_times.py"):
                for line in path.read_text(encoding="utf-8").splitlines():
                    self.assertEqual(write_times(line), line, path.name)

    def test_every_minute(self):
        for minute in range(24 * 60):
            hour, rest = divmod(minute, 60)
            self.assertEqual(write_times(f"Tomorrow at {hour:02}{rest:02}."), f"Tomorrow at {hour:02}:{rest:02}.")

    def test_the_corrected_phrase(self):
        words = [(0.3 * index, 0.3 * index + 0.3, word) for index, word in enumerate(
            "the 11th of December 2026 at 1849.".split())]
        self.assertEqual(phrase_from_words(words), "The 11th of December 2026 at 18:49.")

    def test_live_words_never_show_a_time_that_is_taken_back(self):
        for said, shown in (("tomorrow at 1849 Market Street", 0), ("tomorrow at 1849. Market Street", 0),
                            ("tomorrow at 1200 and rising", 0), ("the meeting is at 1200 people", 0),
                            ("room at 215 am I right", 0), ("at 6.49 pm to 7.30 pm", 0), ("tomorrow at 1849", 0),
                            ("tomorrow at 1849 is the PIN", 0), ("tomorrow at 1849 is fine", 1),
                            ("tomorrow at 1849 please", 1), ("the 11th of December 2026 at 1849 we eat", 1)):
            with self.subTest(said):
                screens = _live(said)
                self.assertEqual([":" in screen for screen in screens], sorted(":" in screen for screen in screens))
                self.assertEqual(":" in screens[-1], bool(shown))

    def test_an_amount_before_the_number(self):
        for word in ("passcode", "passwords", "codes", "PINs", "port", "doses", "glucose", "potassium", "pressure",
                     "inflation", "interest", "rent", "deposit", "versions", "release", "timeouts", "threshold",
                     "batches", "memory", "users", "signups", "followers", "steps", "quote", "invoices", "bills",
                     "gold", "bitcoin"):
            text = f"The {word} on Monday at 1500."
            self.assertEqual(write_times(text), text)

    def test_a_name_stays_as_it_is_listed(self):
        with mock.patch.object(clock_times, "load_names", return_value=("Today at 0915", "The 1200 Club", "Bar")):
            self.assertEqual(write_times("We play Today at 0915 today at 1015."), "We play Today at 0915 today at 10:15.")
            self.assertEqual(write_times("today at 0915"), "today at 09:15")

    def test_it_can_be_turned_off(self):
        with mock.patch.dict(os.environ, NATTERPAD_TIMES="off"):
            for heard in _TIMES:
                self.assertEqual(write_times(heard), heard)

    def test_twice_the_words_take_twice_as_long(self):
        for text in ("Tomorrow at 1849 and then we eat, ", "The meeting is at 1849. ", "1 march 1849 at the ",
                     "from 1000 to 1200 and tomorrow at 1849 people "):
            with self.subTest(text):
                many = text * (30_000 // len(text))
                began = time.perf_counter()
                write_times(many)
                write_times(many, more=True)
                self.assertLess(time.perf_counter() - began, 1.5)

    def test_no_word_is_lost(self):
        for heard, written in _TIMES.items():
            self.assertEqual(re.sub(r"[\d:. ]", "", heard.replace("eighteen hundred", "").replace(" ,", ",")),
                             re.sub(r"[\d:. ]", "", written))


if __name__ == "__main__":
    unittest.main()
