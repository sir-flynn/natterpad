"""A made-up release on a stand-in for GitHub, signed with a key made for the test."""
import hashlib
import json
import os
import ssl
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from nacl.signing import SigningKey

from natterpad.updates import download, state, trust
from natterpad.updates.manifest import FILE_NAME, INSTALLERS, sign
from tests.fake_github import FakeGitHub, content, make_certificate

KEY = SigningKey.generate()
LATEST = f"/releases/latest/download/{FILE_NAME}"
NEWER = "9.0.1"


def describe(version: str = NEWER, data: bytes = b"installer", commit: str = "a" * 40) -> dict:
    entry = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    return {"version": version, "commit": commit, "installers": dict.fromkeys(INSTALLERS, entry)}


def signed(description: object, key: SigningKey = KEY) -> bytes:
    return sign(json.dumps(description).encode(), key)


class UpdateCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.certificate = Path(folder.name, "certificate.pem")
        make_certificate(cls.certificate)

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.github = FakeGitHub(self.certificate)
        self.addCleanup(self.github.close)
        home = dict.fromkeys(("APPDATA", "XDG_CONFIG_HOME", "HOME"), str(self.folder))
        self.patch(mock.patch.dict(os.environ, home))
        context = ssl.create_default_context(cafile=self.certificate)
        self.patch(mock.patch.object(download, "_context", lambda: context))
        self.patch(mock.patch.object(state, "_FILE", self.folder / "state/updates.json"))
        self.patch(mock.patch.multiple(trust, REPOSITORY=self.github.repository, HOSTS=frozenset({self.github.host}),
                                       PUBLIC_KEYS=(KEY.verify_key.encode().hex(),)))

    def patch(self, patcher) -> None:
        patcher.start()
        self.addCleanup(patcher.stop)

    def publish(self, data: bytes) -> None:
        self.github.answers[LATEST] = content(data)

    def publish_installers(self, data: bytes, version: str = NEWER) -> None:
        self.publish(signed(describe(version, data)))
        for name in INSTALLERS.values():
            self.github.answers[f"/releases/download/v{version}/{name.format(version)}"] = content(data)
