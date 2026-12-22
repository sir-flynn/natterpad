import time
import unittest

from natterpad.email_place import is_email


class IsEmailTest(unittest.TestCase):
    def test_email_programs(self):
        for app in ("OUTLOOK", "olk", "Thunderbird", "com.apple.mail"):
            self.assertTrue(is_email(app, "Untitled - Message (HTML)"), app)

    def test_webmail(self):
        for title in ("Inbox (3) - sam@example.com - Gmail - Google Chrome", "Inbox - sam@example.com - Gmail",
                      "Inbox - sam@example.com - Example Ltd Mail - Google Chrome", "Mail - Sam Jones - Outlook",
                      "Inbox - sam@example.com - Gmail and 2 more pages - Personal - Microsoft\u200b Edge",
                      "Mail - Sam Jones - Outlook - Microsoft Edge",
                      "Inbox - sam@example.com - Gmail - Google Chrome – Sam",
                      "Inbox | sam@example.com | Proton Mail — Mozilla Firefox"):
            self.assertTrue(is_email("chrome", title), title)

    def test_other_places(self):
        for app, title in (("chrome", "WhatsApp - Google Chrome"), ("chrome", "Gmail layout - ChatGPT - Google Chrome"),
                           ("chrome", "Outlook - Claude - Google Chrome"), ("chrome", "Fix - Gmail - ChatGPT"),
                           ("chrome", "Outlook | WhatsApp"), ("chrome", "Gmail - Wikipedia - Google Chrome"),
                           ("chrome", "Gmail - Google Search - Google Chrome"), ("chrome", "Outlook | general - Slack"),
                           ("msedge", "Fix - Outlook - Claude - Microsoft Edge"),
                           ("msedge", "sam@example.com - Gmail - ChatGPT - Microsoft Edge"),
                           ("chrome", "Calendar - Sam Jones - Outlook"), ("olk", "People - Sam Jones - Outlook"),
                           ("Code", "a - sam@example.com - Gmail"), ("ptyxis", "Gmail"), ("chrome", ""), ("", "")):
            self.assertFalse(is_email(app, title), (app, title))

    def test_a_hostile_title_takes_no_time(self):
        start = time.perf_counter()
        for title in ("@." * 50_000, " - " * 50_000, "a@b.c - " * 20_000):
            is_email("chrome", title)
        self.assertLess(time.perf_counter() - start, 0.5)


if __name__ == "__main__":
    unittest.main()
