import unittest

from natterpad.email_layout import lay_out


class LayOutTest(unittest.TestCase):
    def test_another_hello_after_the_greeting(self):
        for said, laid_out in (("Hi Sam, hey, did you see it?", "Hi Sam,\n\nHey, did you see it?"),
                               ("Dear Sam, hello from sunny Spain.", "Dear Sam,\n\nHello from sunny Spain."),
                               ("Hi Sam. Hi to the family too.", "Hi Sam,\n\nHi to the family too."),
                               ("Hello, hello again Sam.", "Hello, hello again Sam."),
                               ("Hi, hi I wanted to ask.", "Hi, hi I wanted to ask.")):
            self.assertEqual(lay_out(said), laid_out)

    def test_a_whole_email(self):
        self.assertEqual(lay_out("Hi John, thanks for the report. Can we meet on Tuesday? Kind regards, Sam. "),
                         "Hi John,\n\nThanks for the report. Can we meet on Tuesday?\n\nKind regards,\nSam ")

    def test_without_a_sign_off_none_is_added(self):
        self.assertEqual(lay_out("Dear Dr. Smith, I am writing about the invoice."),
                         "Dear Dr. Smith,\n\nI am writing about the invoice.")

    def test_greetings(self):
        for said, greeting in (("Hello.", "Hello,"), ("Hi all,", "Hi all,"), ("Hi there!", "Hi there,"),
                               ("Good morning, everyone.", "Good morning everyone,"), ("Hey Jo!", "Hey Jo,"),
                               ("Good afternoon team.", "Good afternoon team,"), ("Hi Ann and Bob,", "Hi Ann and Bob,"),
                               ("Dear Sir or Madam,", "Dear Sir or Madam,"),
                               ("Hello, hello Sam,", "Hello hello Sam,"), ("Hey hey!", "Hey hey,"),
                               ("Hi Mary-Ann O'Neill,", "Hi Mary-Ann O'Neill,")):
            with self.subTest(said):
                self.assertEqual(lay_out(f"{said} the file is attached."), f"{greeting}\n\nThe file is attached.")

    def test_sentences_that_only_begin_like_a_greeting(self):
        for text in ("Hi I wanted to ask about this.", "Hello Can you help?", "Highly likely, I think.",
                     "Dear me, that is late.", "Hi thanks for that.", "I said hi John, and left.",
                     "Hi Sam and Jo can you look?", "Dear John Smith I am writing.", "Hi Monday works for me.",
                     "Hi Has it arrived?", "Hi Dr. Smith I am late.", "Hi Mrs. Jones can you look?",
                     "Hi all of you.", "Morning meetings, as ever, run late."):
            with self.subTest(text):
                self.assertEqual(lay_out(text), text)

    def test_a_name_that_begins_small_stays_so(self):
        self.assertEqual(lay_out("Hi Jo, scOS is down."), "Hi Jo,\n\nscOS is down.")

    def test_sign_offs(self):
        for said, closing in (("Best wishes, Sam Jones", "Best wishes,\nSam Jones"), ("Many thanks.", "Many thanks,"),
                              ("Yours sincerely, Sam.", "Yours sincerely,\nSam"),
                              ("All the best, Sam.", "All the best,\nSam"),
                              ("Kind regards Sam", "Kind regards,\nSam"), ("Kind Regards.", "Kind regards,")):
            with self.subTest(said):
                self.assertEqual(lay_out(f"It is attached. {said}"), f"It is attached.\n\n{closing}")

    def test_sentences_that_only_end_like_a_sign_off(self):
        for text in ("Please give him my kind regards.", "Many thanks for the help.", "It works now. Thanks.",
                     "Send my best wishes to Sam.", "Thanks, John, for that.", "That is the best, Sam.",
                     "Sounds good. Thanks John.", "When? Best Monday.", "Sounds good. Thanks, John.",
                     "Thanks, John.", "Many thanks."):
            with self.subTest(text):
                self.assertEqual(lay_out(text), text)

    def test_nobody_signs_off_as_the_person_they_greet(self):
        self.assertEqual(lay_out("Hi John, that is great. Thanks, John."), "Hi John,\n\nThat is great. Thanks, John.")

    def test_names_that_only_look_alike(self):
        for greeted, signed in ("John", "Jo"), ("Samantha", "Sam"), ("Anna", "Ann"):
            self.assertEqual(lay_out(f"Hi {greeted}, it is done. Cheers, {signed}."),
                             f"Hi {greeted},\n\nIt is done.\n\nCheers,\n{signed}")

    def test_a_comma_before_the_sign_off_becomes_a_full_stop(self):
        self.assertEqual(lay_out("See you then, kind regards, Sam."), "See you then.\n\nKind regards,\nSam")

    def test_in_parts(self):
        self.assertEqual(lay_out("Hi John. "), "Hi John,\n\n")
        self.assertEqual(lay_out("Hello John, he said.", at_start=False), "Hello John, he said.")
        self.assertEqual(lay_out("Kind regards, Sam.", at_start=False, follows=True), "\n\nKind regards,\nSam")
        self.assertEqual(lay_out("Kind regards. ", follows=True), "\n\nKind regards, ")
        self.assertEqual(lay_out("It is done. Kind regards, Sam.", follows=True), "It is done.\n\nKind regards,\nSam")

    def test_nothing_else_is_changed(self):
        for text in ("", " ", "Fix the test and push it. ", "Can you check line 40, please?"):
            self.assertEqual(lay_out(text), text)


if __name__ == "__main__":
    unittest.main()
