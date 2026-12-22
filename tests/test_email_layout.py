import unittest

from natterpad.email_layout import lay_out


class LayOutTest(unittest.TestCase):
    def test_a_whole_email(self):
        self.assertEqual(lay_out("Hi John, thanks for the report. Can we meet on Tuesday? Kind regards, Sam."),
                         "Hi John,\n\nThanks for the report. Can we meet on Tuesday?\n\nKind regards,\nSam")

    def test_without_a_sign_off_none_is_added(self):
        self.assertEqual(lay_out("Dear Dr. Smith, I am writing about the invoice."),
                         "Dear Dr. Smith,\n\nI am writing about the invoice.")

    def test_greetings(self):
        for said, greeting in (("Hello.", "Hello,"), ("Hi all,", "Hi all,"),
                               ("Good morning, everyone.", "Good morning everyone,"),
                               ("Good afternoon team.", "Good afternoon team,"), ("Hi Ann and Bob,", "Hi Ann and Bob,"),
                               ("Dear Sir or Madam,", "Dear Sir or Madam,"), ("Hey Jo!", "Hey Jo,"),
                               ("Hi Mary-Ann O'Neill,", "Hi Mary-Ann O'Neill,"), ("Hi John", "Hi John,"),
                               ("Hi there", "Hi there,")):
            with self.subTest(said):
                self.assertEqual(lay_out(f"{said} the file is attached."), f"{greeting}\n\nThe file is attached.")

    def test_not_greetings(self):
        for text in ("Hi I wanted to ask about this.", "Hello Can you help?", "Highly likely, I think.",
                     "Dear me, that is late.", "Hi thanks for that.", "I said hi John, and left.",
                     "Morning meetings, as ever, run late."):
            with self.subTest(text):
                self.assertEqual(lay_out(text), text)

    def test_sign_offs(self):
        for said, closing in (("Best wishes, Sam Jones", "Best wishes,\nSam Jones"), ("Many thanks.", "Many thanks,"),
                              ("Yours sincerely, Sam.", "Yours sincerely,\nSam"), ("Cheers, Sam.", "Cheers,\nSam"),
                              ("Thanks Sam", "Thanks,\nSam"), ("Kind Regards.", "Kind regards,")):
            with self.subTest(said):
                self.assertEqual(lay_out(f"It is attached. {said}"), f"It is attached.\n\n{closing}")

    def test_not_sign_offs(self):
        for text in ("Please give him my kind regards.", "Many thanks for the help.", "It works now. Thanks.",
                     "Send my best wishes to Sam.", "Thanks, John, for that.", "That is the best, Sam."):
            with self.subTest(text):
                self.assertEqual(lay_out(text), text)

    def test_a_comma_before_the_sign_off_becomes_a_full_stop(self):
        self.assertEqual(lay_out("See you then, kind regards, Sam."), "See you then.\n\nKind regards,\nSam")

    def test_in_parts(self):
        self.assertEqual(lay_out("Hi John."), "Hi John,\n\n")
        self.assertEqual(lay_out("Hello John, he said.", at_start=False), "Hello John, he said.")
        self.assertEqual(lay_out("Kind regards, Sam.", at_start=False), "\n\nKind regards,\nSam")

    def test_nothing_else_is_changed(self):
        for text in ("", "Fix the test and push it.", "Can you check line 40, please?"):
            self.assertEqual(lay_out(text), text)


if __name__ == "__main__":
    unittest.main()
