"""Which speech model Linux loads, and where, with and without an NVIDIA GPU."""
import os
import sys
import tempfile
import unittest
from unittest import mock

if sys.platform != "linux":
    raise unittest.SkipTest("Linux only")

from natterpad.config import CPU_MODEL, CPU_REVISION, PINNED_MODEL, PINNED_REVISION
from natterpad.linux import model


class LinuxModelTest(unittest.TestCase):
    def load(self, gpus, error=None, **chosen):
        """The arguments of each attempt to load a model."""
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": folder, "HOME": folder, **chosen}), \
                mock.patch.object(model.ctranslate2, "get_cuda_device_count", return_value=gpus), \
                mock.patch.object(model, "WhisperModel", side_effect=[error, None] if error else None) as whisper:
            model.load_model()
        return [(*call.args, call.kwargs["device"], call.kwargs["compute_type"], call.kwargs["revision"])
                for call in whisper.call_args_list]

    def test_uses_the_gpu_when_there_is_one(self):
        self.assertEqual(self.load(1), [(PINNED_MODEL, "cuda", "int8_float16", PINNED_REVISION)])

    def test_uses_a_smaller_model_on_the_cpu_without_one(self):
        on_cpu = [(CPU_MODEL, "cpu", "int8", CPU_REVISION)]
        for chosen in ({}, {"NATTERPAD_COMPUTE": "int8_float16"}):
            with self.subTest(chosen), self.assertLogs("natterpad.linux.model", "WARNING"):
                self.assertEqual(self.load(0, **chosen), on_cpu)

    def test_choosing_the_gpu_insists_on_it(self):
        self.assertEqual(self.load(0, NATTERPAD_DEVICE="cuda"), [(PINNED_MODEL, "cuda", "int8_float16", PINNED_REVISION)])

    def test_the_cpu_can_be_chosen(self):
        self.assertEqual(self.load(1, NATTERPAD_DEVICE="cpu", NATTERPAD_COMPUTE="float32"),
                         [(CPU_MODEL, "cpu", "float32", CPU_REVISION)])
        self.assertEqual(self.load(1, NATTERPAD_DEVICE="cpu", NATTERPAD_MODEL="base.en"),
                         [("base.en", "cpu", "int8", None)])

    def test_a_missing_model_is_downloaded_but_a_gpu_problem_is_not_retried(self):
        self.assertEqual(len(self.load(1, OSError("not in the cache"))), 2)
        with self.assertRaises(RuntimeError):
            self.load(1, RuntimeError("CUDA failed with error out of memory"))


if __name__ == "__main__":
    unittest.main()
