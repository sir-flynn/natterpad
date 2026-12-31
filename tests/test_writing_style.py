import unittest

from natterpad.page_title import site
from natterpad.styles import parse
from natterpad.writing_style import Style, in_app, pick, styled

_FRIENDS = Style("WhatsApp", full_stop=False)
_MUM = Style("WhatsApp", "Mum", "xx", False)
_SAM = Style("WhatsApp", "Sam", "x")


class StyledTest(unittest.TestCase):
    def test_no_full_stop(self):
        for text, expected in (("See you at six. ", "See you at six "), ("Six. Or seven. ", "Six. Or seven "),
                               ("Is that ok? ", "Is that ok? "), ("Great! ", "Great! "), ("Well... ", "Well... "),
                               ("At six p.m. ", "At six p.m. "), ("See you ", "See you "), (" ", " "), ("", "")):
            with self.subTest(text):
                self.assertEqual(styled(text, _FRIENDS), expected)

    def test_an_ending(self):
        for text, expected in (("See you at six. ", "See you at six xx "), ("Is that ok? ", "Is that ok? xx "),
                               ("I am in TK Maxx. ", "I am in TK Maxx xx "), ("See you xx. ", "See you xx "),
                               ("See you XX ", "See you XX "), ("xx ", "xx "), (" ", " ")):
            with self.subTest(text):
                self.assertEqual(styled(text, _MUM), expected)

    def test_an_ending_after_the_full_stop(self):
        self.assertEqual(styled("See you at six. ", _SAM), "See you at six. x ")
        self.assertEqual(styled("See you x. ", _SAM), "See you x. ")
        self.assertEqual(styled("Lots of love. ", _SAM._replace(ending="Of love")), "Lots of love. ")


class LineTest(unittest.TestCase):
    def test_a_style_is_shown_as_its_line(self):
        for line in ("WhatsApp = no full stop", "WhatsApp, Mum = no full stop, end with xx",
                     "WhatsApp, Smith, Jo = end with See ya",
                     "WhatsApp, Sam = full stop"):
            self.assertEqual(str(parse(line)), line)


class WhereTest(unittest.TestCase):
    def test_the_website_in_a_title(self):
        for title, expected in (("(3) WhatsApp - Google Chrome", "WhatsApp"), ("WhatsApp - Brave", "WhatsApp"),
                                ("(12+) WhatsApp — Mozilla Firefox", "WhatsApp"), ("WhatsApp", "WhatsApp"),
                                ("WhatsApp and 2 more pages - Personal - Microsoft\u200b Edge", "WhatsApp"),
                                ("WhatsApp - Wikipedia - Brave", "Wikipedia"), ("", ""),
                                ("whatsapp - Google Search - Google Chrome", "Google Search")):
            with self.subTest(title):
                self.assertEqual(site("brave", title), expected)
        self.assertEqual(site("Code", "WhatsApp"), "", "only a browser shows websites")

    def test_which_app(self):
        styles = (_FRIENDS, _MUM, Style("Slack"))
        for app, title, expected in (("Brave Browser", "(3) WhatsApp - Brave", styles[:2]),
                                     ("whatsapp", "", styles[:2]),
                                     ("Brave Browser", "WhatsApp - Wikipedia - Brave", ()), ("", "", ()),
                                     ("gedit", "WhatsApp", ()), ("Slack", "general - WhatsApp", styles[2:])):
            with self.subTest(app=app, title=title):
                self.assertEqual(in_app(styles, app, title), expected)

    def test_which_person(self):
        for box, expected in (("Type a message to Mum", _MUM), ("Message to mum", _MUM), ("Write to  Mum ", _MUM),
                              ("Type a message to \u2068Mum\u2069", _MUM), ("Type a message to Sam", _SAM),
                              ("Type a message to group Mum", _FRIENDS), ("Type a message to Mum 2", _FRIENDS),
                              ("Type a message to Mum's Book Club", _FRIENDS), ("Type a message to Müm", _FRIENDS),
                              ("Type a message to Mum 🏠", _FRIENDS), ("Mum", _FRIENDS), ("", _FRIENDS),
                              ("Search or start a new chat", _FRIENDS), ("Type a message to ", _FRIENDS)):
            with self.subTest(box):
                self.assertEqual(pick((_FRIENDS, _MUM, _SAM), box), expected)
        self.assertIsNone(pick((_MUM,), "Type a message to Jo"))
        self.assertIsNone(pick((), ""))

    def test_names_that_look_alike_are_not_mixed_up(self):
        for one, other in (("Sam 🏠", "Sam 💼"), ("नेहा", "नहा"), ("मीनु", "मीना"), ("แม่", "แม"), ("Zoë", "Zoe"),
                           ("Strauß", "Strauss")):
            with self.subTest(one):
                self.assertIsNone(pick((Style("WhatsApp", one, "xx"),), f"Type a message to {other}"))
                self.assertIsNotNone(pick((Style("WhatsApp", one, "xx"),), f"Type a message to {one}"))

    def test_the_last_line_for_a_person_counts(self):
        changed = _MUM._replace(ending="x")
        self.assertEqual(pick((_MUM, changed), "Type a message to Mum"), changed)


if __name__ == "__main__":
    unittest.main()
