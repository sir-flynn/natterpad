import unittest

from natterpad.email_place import is_email


class IsEmailTest(unittest.TestCase):
    def test_email_programs(self):
        for app in ("OUTLOOK", "olk", "Thunderbird", "com.apple.mail"):
            self.assertTrue(is_email(app, ""), app)

    def test_webmail(self):
        for title in ("Inbox (3) - sam@example.com - Gmail - Google Chrome", "Gmail",
                      "Inbox - sam@example.com - Example Ltd Mail - Google Chrome", "Mail - Sam Jones - Outlook",
                      "Inbox - sam@example.com - Gmail and 2 more pages - Personal - Microsoft Edge",
                      "Inbox | Proton Mail — Mozilla Firefox"):
            self.assertTrue(is_email("chrome", title), title)

    def test_other_places(self):
        for app, title in (("chrome", "WhatsApp - Google Chrome"), ("chrome", "Gmail layout - ChatGPT - Google Chrome"),
                           ("chrome", "Claude"), ("Code", "Gmail - notes.md"), ("ptyxis", "Gmail"), ("WhatsApp", ""),
                           ("chrome", "Google Contacts"), ("", "")):
            self.assertFalse(is_email(app, title), (app, title))


if __name__ == "__main__":
    unittest.main()
