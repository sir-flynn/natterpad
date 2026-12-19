"""The first-run downloads. Set NATTERPAD_TEST_CUDA=1 to fetch the real 1.2 GB of CUDA libraries."""
import ctypes
import hashlib
import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

if sys.platform != "win32":
    raise unittest.SkipTest("Windows only")

from natterpad.windows.cuda import Wheel, enable_cuda, install
from natterpad.windows.paths import CUDA_DIR


class InstallTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name, "cuda")
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("nvidia/bin/example.dll", b"library")
            archive.writestr("../../escape.dll", b"library")
            archive.writestr("nvidia/readme.txt", b"text")
        source = Path(folder.name, "example.whl")
        source.write_bytes(data.getvalue())
        self.wheel = Wheel(source.as_uri(), hashlib.sha256(data.getvalue()).hexdigest(), len(data.getvalue()))

    def test_only_libraries_are_unpacked(self):
        seen = []
        [target] = install((self.wheel,), self.root, lambda done, total: seen.append((done, total)))
        self.assertEqual(sorted(path.name for path in target.iterdir()), ["escape.dll", "example.dll"])
        self.assertEqual(seen, [(self.wheel.size, self.wheel.size)])
        install((self.wheel,), self.root, lambda done, total: seen.append((done, total)))
        self.assertEqual(len(seen), 1, "a complete library is not downloaded again")

    def test_changed_download_is_refused(self):
        with self.assertRaises(RuntimeError):
            install((self.wheel._replace(sha256="0" * 64),), self.root, lambda _done, _total: None)
        self.assertFalse((self.root / "example").exists())


@unittest.skipUnless(os.environ.get("NATTERPAD_TEST_CUDA"), "large download")
class CudaTest(unittest.TestCase):
    def test_pinned_libraries_load_by_name(self):
        enable_cuda(lambda _done, _total: None)
        names = sorted(path.name for path in CUDA_DIR.glob("*/*.dll"))
        self.assertIn("cublas64_12.dll", names)
        self.assertTrue(any(name.startswith("cudnn_ops64_9") for name in names), names)
        for name in names:
            with self.subTest(name):
                ctypes.WinDLL(name, winmode=0)  # the search CTranslate2 uses
