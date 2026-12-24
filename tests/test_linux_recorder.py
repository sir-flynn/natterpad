"""The microphone is read through pw-record, whose options depend on its version."""
import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from natterpad import consent
from natterpad.config import OTHER_MAX_RECORDING_SECONDS
from natterpad.linux import default_microphone, recorder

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
_MIC, _NAME = "alsa_input.headset", "Headset of Somebody"


def _dump(default, media_class="Audio/Source", device_class="sound"):
    """What pw-dump says about one input, and about which is the default."""
    props = {"node.name": _MIC, "node.description": _NAME, "media.class": media_class, "device.class": device_class}
    things = [{"type": "PipeWire:Interface:Metadata", "metadata": [
                  {"key": "default.configured.audio.source", "value": {"name": "alsa_input.unplugged"}},
                  {"key": "default.audio.source", "value": {"name": default}}]},
              {"type": "PipeWire:Interface:Node", "info": {"props": props}},
              {"type": "PipeWire:Interface:Node", "info": None},  # one that is just going away
              {"type": "PipeWire:Interface:Core", "info": {}}]
    return f"#!/bin/sh\ncat <<'END'\n{json.dumps(things)}\nEND\n"


@unittest.skipUnless(sys.platform == "linux", "for Linux")
class RecorderTest(unittest.TestCase):
    def install(self, script, name="pw-record"):
        """Put a made-up program first on the path."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        program = Path(folder.name, name)
        program.write_text(script)
        program.chmod(program.stat().st_mode | stat.S_IXUSR)
        path = mock.patch.dict(os.environ, PATH=f"{folder.name}:{os.environ['PATH']}")
        path.start()
        self.addCleanup(path.stop)
        recorder._raw_option.cache_clear()
        self.addCleanup(recorder._raw_option.cache_clear)

    def agree(self):
        """To the first microphone that is used from now on."""
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        folder = mock.patch.object(consent.settings, "config_dir", return_value=Path(home.name))
        folder.start()
        self.addCleanup(folder.stop)
        with mock.patch.object(recorder, "PipeWireSource") as opened, self.assertRaises(consent.NewMicrophone) as news:
            recorder.start_other_recording()
        opened.assert_not_called()
        self.assertEqual(str(news.exception), f"Now using {_NAME}. Hold again to talk.")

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

    def test_a_recording_never_moves_to_another_microphone(self):
        self.install("#!/bin/sh\n[ \"$*\" = --help ] || { printf '%s' \"$*\"; exec sleep 30; }\n")
        with mock.patch.object(recorder.subprocess, "Popen", wraps=recorder.subprocess.Popen) as started:
            recorder.PipeWireSource("mic", lambda _chunk: None).close()
        options = started.call_args.args[0]
        self.assertEqual(options[options.index("--target") + 1], "mic")
        for rule in ("dont-fallback", "dont-reconnect", "dont-move"):
            self.assertIn(f"node.{rule} = true", options[options.index("-P") + 1])

    def test_many_complaints_do_not_stop_the_sound(self):
        self.assertEqual(self.first_sound(_CHATTY), b"s" * 3200)

    def test_the_default_input_only_if_it_is_a_microphone(self):
        for script, expected in ((_dump(_MIC), _MIC), (_dump(_MIC, "Audio/Source/Virtual"), _MIC),
                                 (_dump(_MIC, "Audio/Sink"), None), (_dump(_MIC, device_class="monitor"), None),
                                 (_dump("alsa_output.speakers.monitor"), None), ("#!/bin/sh\n", None)):
            with self.subTest(script):
                self.install(script, "pw-dump")
                self.assertEqual(default_microphone.find_default(), expected and (_MIC, _NAME))

    def test_the_other_microphone_is_never_named_in_the_log(self):
        self.install(_dump(_MIC), "pw-dump")
        self.install(f'#!/bin/sh\n[ "$*" = --help ] || echo "error: no {_MIC}" >&2\n')
        self.agree()
        with self.assertLogs(recorder.log, "INFO") as logs:
            rec = recorder.start_other_recording()
            self.addCleanup(rec.abort)
            rec._source._reader.join(5)
        self.assertEqual([record.getMessage() for record in logs.records],
                         ["recording from another microphone",
                          "pw-record stopped by itself: error: no the microphone"])
        self.assertFalse(rec.keypad)
        self.assertEqual(rec.other_microphone, _NAME)
        self.assertEqual(rec._limit.interval, OTHER_MAX_RECORDING_SECONDS)

    def test_the_chosen_microphone_or_none(self):
        self.install(_dump(_MIC), "pw-dump")
        self.assertEqual(default_microphone.find_all(), [(_MIC, _NAME)])
        self.agree()
        with mock.patch.object(recorder, "Recording") as opened, mock.patch.object(recorder, "find_default") as system:
            consent.choose(consent.Microphone(_MIC, _NAME))
            with self.assertLogs(recorder.log, "INFO"):
                self.assertIs(recorder.start_other_recording(), opened.return_value)
            consent.choose(consent.Microphone("yeti", "Yeti"))
            with self.assertRaises(consent.MissingMicrophone) as why:
                recorder.start_other_recording()
        self.assertIn("Yeti is not connected", str(why.exception))
        system.assert_not_called()
        opened.assert_called_once()

    def test_without_an_answer_there_are_no_microphones(self):
        for script in ("#!/bin/sh\n", "#!/bin/sh\necho oops\n"):
            self.install(script, "pw-dump")
            self.assertEqual(default_microphone.find_all(), [])

    def test_the_keypad_key_never_opens_another_microphone(self):
        self.install(_dump(_MIC), "pw-dump")
        self.install("#!/bin/sh\necho 'node.name = \"alsa_input.headset\"'\n", "pw-cli")
        with mock.patch.object(recorder, "PipeWireSource") as opened, self.assertLogs(recorder.log, "WARNING"):
            self.assertIsNone(recorder.start_recording())
        opened.assert_not_called()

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
