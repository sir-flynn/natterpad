"""The microphone is read through pw-record, whose options depend on its version."""
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from natterpad.linux import recorder

_OLD = """#!/bin/sh
case "$*" in
  --help) echo "  --format  Sample format";;
  *--raw*) echo "pw-record: unrecognized option '--raw'" >&2; exit 1;;
  *) head -c 3200 /dev/zero | tr '\\0' s; exec sleep 30;;
esac
"""
_NEW = """#!/bin/sh
case "$*" in
  --help) echo "  -a, --raw  RAW mode";;
  *--raw*) head -c 3200 /dev/zero | tr '\\0' s; exec sleep 30;;
  *) head -c 3200 /dev/zero | tr '\\0' h; exec sleep 30;;
esac
"""
_CHATTY = """#!/bin/sh
[ "$*" = --help ] && exit
head -c 200000 /dev/zero >&2
head -c 3200 /dev/zero | tr '\\0' s; exec sleep 30
"""
_BROKEN = """#!/bin/sh
[ "$*" = --help ] || echo "error: no such target" >&2
"""


@unittest.skipUnless(sys.platform == "linux", "for Linux")
class RecorderTest(unittest.TestCase):
    def install(self, script):
        """Put a made-up pw-record first on the path."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        program = Path(folder.name, "pw-record")
        program.write_text(script)
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
        path = mock.patch.dict(os.environ, PATH=f"{folder.name}:{os.environ['PATH']}")
        path.start()
        self.addCleanup(path.stop)
        recorder._raw_option.cache_clear()
        self.addCleanup(recorder._raw_option.cache_clear)

    def first_sound(self, script):
        self.install(script)
        heard, arrived = [], threading.Event()
        source = recorder.PipeWireSource("mic", lambda chunk: (heard.append(chunk), arrived.set()))
        self.assertTrue(arrived.wait(5))
        source.close()
        return b"".join(heard)

    def test_old_and_new_versions_send_plain_sound(self):
        for name, script in ("old", _OLD), ("new", _NEW):
            with self.subTest(name), self.assertNoLogs(recorder.log):
                self.assertEqual(self.first_sound(script), b"s" * 3200)

    def test_many_complaints_do_not_stop_the_sound(self):
        self.assertEqual(self.first_sound(_CHATTY), b"s" * 3200)

    def test_says_why_it_stopped_by_itself(self):
        self.install(_BROKEN)
        with self.assertLogs(recorder.log, "WARNING") as logs:
            source = recorder.PipeWireSource("mic", lambda _chunk: None)
            source._reader.join(5)
            source.close()
        self.assertEqual([record.getMessage() for record in logs.records],
                         ["pw-record stopped by itself: error: no such target"])


if __name__ == "__main__":
    unittest.main()
