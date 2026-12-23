import os
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

from natterpad.cleanup import spell_names
from natterpad.names import DEFAULT_NAMES, Name, add, load_names, names_file, read, remove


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
        with self.assertLogs("natterpad.names", "WARNING"):
            self.assertEqual(load_names(), DEFAULT_NAMES)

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
