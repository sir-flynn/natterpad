import os
import tempfile
import unittest
from unittest import mock

from natterpad.cleanup import _spelling_pattern, spell_names
from natterpad.names import DEFAULT_NAMES, load_names, names_file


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
        with mock.patch("natterpad.cleanup._SPELLINGS", [(_spelling_pattern(r"AC\DC"), r"AC\DC")]):
            self.assertEqual(spell_names(r"play ac\dc"), r"play AC\DC")
