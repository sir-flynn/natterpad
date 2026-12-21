import sys
import time
import unittest
import weakref
from types import SimpleNamespace
from unittest import mock

from natterpad.config import TAIL_SECONDS

_SOUND_DEVICE = SimpleNamespace(RawInputStream=mock.Mock(), PortAudioError=OSError,
                                query_devices=lambda _index: {"name": "Microphone (AU05)"})
with mock.patch.dict(sys.modules, sounddevice=_SOUND_DEVICE):
    from natterpad.desktop.microphone import AudioSystem, Microphone


class MicrophoneTest(unittest.TestCase):
    def test_a_finished_phrase_is_not_kept_in_memory(self):
        microphone = Microphone(AudioSystem("test"))
        with mock.patch.object(microphone, "_find", return_value=1):
            rec = microphone.start_recording()
        _SOUND_DEVICE.RawInputStream.call_args.kwargs["callback"](b"\x00\x40", 1, None, None)
        self.assertEqual(rec.samples().tolist(), [0.5])
        kept = weakref.ref(rec), weakref.ref(rec._sound)
        rec.release()
        rec.stop()
        _SOUND_DEVICE.RawInputStream.return_value.close.assert_called_once_with()
        del rec
        time.sleep(TAIL_SECONDS + 0.2)  # until the timer that closes the microphone has gone
        self.assertFalse(microphone.silent())
        self.assertEqual([ref() for ref in kept], [None, None])
