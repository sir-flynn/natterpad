import os
import re
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from natterpad.cleanup import append_words
from natterpad.name_matcher import spell_names
from natterpad.names import DEFAULT_NAMES, Name, add, load_names, names_file, read, remove
from natterpad.spelling import every_spelling, respell


class NamesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.dict(os.environ, dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), folder.name))
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, data: bytes):
        names_file().parent.mkdir(parents=True)
        names_file().write_bytes(data)

    def test_defaults_without_a_file(self):
        self.assertEqual(load_names(), DEFAULT_NAMES)

    def test_file_replaces_the_defaults(self):
        self.write("# help\r\nÉcole\r\n\r\n  Mac Mini \r\n".encode("utf-8-sig"))
        self.assertEqual(load_names(), ("École", "Mac Mini"))

    def test_unreadable_file_keeps_the_defaults(self):
        self.write(b"\xff\xfe\x00")
        with self.assertLogs("natterpad.names", "WARNING") as logs:
            for _ in range(3):
                self.assertEqual(load_names(), DEFAULT_NAMES)
        self.assertEqual(len(logs.output), 1)

    def test_backslash_in_a_name(self):
        self.write(rb"AC\DC")
        self.assertEqual(spell_names(r"play ac\dc"), r"play AC\DC")

    def test_how_a_name_is_misheard(self):
        self.write("scOS = scoss, es cos ,\nE=mc2\nC++\nMac Mini = mini\nBaz = mac\nEmpty =\n".encode())
        self.assertEqual(load_names(), ("scOS", "E=mc2", "C++", "Mac Mini", "Baz", "Empty"))
        text = spell_names("Scoss's plan, ES COS and es-cos. Mini, mac mini, mac")
        self.assertEqual(text, "scOS's plan, scOS and scOS. Mac Mini, Mac Mini, Baz")
        self.assertEqual(spell_names(text), text, "a second look changes nothing")
        same = "scossed, discoss, es cosy, minister, macs, l'es cos, does coss, yes cos, uses cos"
        self.assertEqual(spell_names(same), same, "only whole words are changed")

    def test_the_longest_is_tried_first(self):
        self.write(b"Cloud = clout\nClaude Code = clout code\nGit\n")
        self.assertEqual(spell_names("clout, clout code and git"), "Cloud, Claude Code and Git")

    def test_only_what_is_listed_changes(self):
        self.write(b"scOS = scoss, es cos\n")
        text = (Path(__file__).parents[1] / "SECURITY.md").read_text(encoding="utf-8")
        self.assertEqual(re.sub("scOS", "", spell_names(text + " scoss")), re.sub("scOS", "", text + " "))

    def test_adding_and_removing_what_is_heard(self):
        self.write(b"# mine\nscOS = scoss\nAcme\n")
        self.assertEqual(add("SCOS", ["es cos", "Scoss", "scos"]).after, Name("SCOS", ("scoss", "es cos")))
        self.assertEqual(add("scOS").after, Name("scOS", ("scoss", "es cos")))
        self.assertEqual(names_file().read_text(), "# mine\nAcme\nscOS = scoss, es cos\n")
        for name, heard in (("scOS", ["ACME"]), ("Zed", ["es cos"]), ("Es Cos", []), ("Zed", ["a, b"]), ("Zed", ["a"]),
                            ("a = b", []), ("# x", [])):
            with self.subTest(name), self.assertRaises(ValueError):
                add(name, heard)
        remove("scos", ["scoss"])
        self.assertEqual(read(), (Name("Acme"), Name("scOS", ("es cos",))))
        with self.assertRaises(ValueError):
            remove("scOS", ["scoss"])
        remove("scOS")
        self.assertEqual(names_file().read_text(), "# mine\nAcme\n")

    def test_the_same_letters_are_the_same_name(self):
        self.write(b"Node.js = no jazz\n")
        self.assertEqual(add("NodeJS", ["nodejs"]).after, Name("NodeJS", ("no jazz",)))
        with self.assertRaisesRegex(ValueError, "already stands for"):
            add("Zed", ["node js"])
        self.assertEqual(remove("node js").name, "NodeJS")

    def test_british_and_american_spelling_of_what_is_heard(self):
        self.write(b"Kolorway = colour way\nTokenly = tokenize lee\nMeterly = metre lee\n")
        for text in ("color way", "Colour Way"):
            for language in ("english", "american"):
                with self.subTest(text, language=language), \
                        mock.patch.dict(os.environ, NATTERPAD_LANGUAGE=language):
                    self.assertEqual(respell(spell_names(text)), "Kolorway", "the review")
                    self.assertEqual(append_words("", respell(text)), "Kolorway", "the live words")
        self.assertEqual(spell_names("tokenise lee, meter lee"), "Tokenly, Meterly")

    def test_many_words_with_two_spellings(self):
        self.assertEqual(every_spelling("colour way"), ["colour way", "color way"])
        self.assertEqual(len(every_spelling("colour " * 16)), 2)
        self.write(("Zed = " + "colour " * 16).encode())
        self.assertEqual([spell_names(" ".join([word] * 16)) for word in ("colour", "color")], ["Zed", "Zed"])
        for word in ("enterprise", "promise", "raise", "praise", "noise"):
            self.assertEqual(every_spelling(word), [word])

    def test_a_long_list_is_fast(self):
        rows = [f"Name{number} = " + ", ".join(f"n{number} form{form}" for form in range(8)) for number in range(200)]
        self.write("\n".join(rows).encode())
        text = "the quick words of a phrase that somebody has just said n7 form3 " * 5
        spell_names(text)
        start = time.perf_counter()
        for _ in range(10):
            result = spell_names(text)
        self.assertLess(time.perf_counter() - start, 0.1, "10 ms each; it takes less than 1")
        self.assertEqual(result, text.replace("n7 form3", "Name7"))

    @unittest.skipIf(sys.platform == "win32", "Windows has neither of these")
    def test_a_link_and_the_rights_of_the_file_are_kept(self):
        names_file().parent.mkdir(parents=True)
        real = names_file().parent / "dotfiles"
        real.write_text("scOS\n")
        real.chmod(0o600)
        names_file().symlink_to(real)
        add("Acme")
        self.assertTrue(names_file().is_symlink())
        self.assertEqual((real.read_text(), real.stat().st_mode & 0o777), ("scOS\nAcme\n", 0o600))
        real.chmod(0o644)
        remove("Acme")
        self.assertEqual(real.stat().st_mode & 0o777, 0o644)

    def test_a_damaged_file_is_left_alone(self):
        self.write(b"\xff\xfe\x00")
        for change in (add, remove):
            with self.assertRaisesRegex(ValueError, "can't be read"):
                change("scOS")
        self.assertEqual(names_file().read_bytes(), b"\xff\xfe\x00")

    def test_many_writers_lose_nothing(self):
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(add, [f"Project {number}" for number in range(40)]))
        self.assertEqual(len(load_names()), len(DEFAULT_NAMES) + 40)
