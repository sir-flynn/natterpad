import random
import unittest

from vibekey.edits import find_edits, worth_moving_for

_WORDS = "the cat, cat. sat Sat on a a mat mat, it's WhatsApp 7 then than".split()


def apply(old, edits):
    for start, end, new in edits:
        old = old[:start] + new + old[end:]
    return old


class EditsTest(unittest.TestCase):
    def test_any_change_can_be_made(self):
        rng = random.Random(1)
        for _ in range(5000):
            old = " ".join(rng.choices(_WORDS, k=rng.randint(0, 15)))
            words = [rng.choice(_WORDS) if rng.random() < 0.2 else word for word in old.split()]
            new = " ".join(word for word in words if rng.random() > 0.1) + rng.choice(["", " "])
            edits = find_edits(old, new)
            self.assertEqual(apply(old, edits), new)
            self.assertEqual(edits, sorted(edits, reverse=True))

    def test_a_comma_is_a_one_letter_edit(self):
        self.assertEqual(find_edits("I went home then slept", "I went home, then slept"), [(11, 11, ",")])

    def test_when_moving_is_worth_it(self):
        old = "please send the report to everyone in the office today"
        for new, expected in ((old.replace("report", "report,"), True), (old + ".", False),
                              (old.replace("today", "now"), False), (old.upper(), False)):
            with self.subTest(new):
                self.assertEqual(worth_moving_for(find_edits(old, new), old, new), expected)


if __name__ == "__main__":
    unittest.main()
