"""Which releases are accepted, and which downloads. GitHub is a server on this computer."""
import io
import time
import tomllib
import unittest
from pathlib import Path
from unittest import mock

from nacl.signing import SigningKey

from natterpad.updates import download, trust
from natterpad.updates.download import fetch_small, save, verify
from natterpad.updates.errors import Unreachable, UpdateError
from natterpad.updates.manifest import INSTALLERS, read
from natterpad.updates.releases import find_newer
from natterpad.version import VERSION, Version, parse
from tests.fake_github import content, redirect
from tests.update_case import KEY, LATEST, NEWER, UpdateCase, describe, signed

CONTEXT = download._context  # the real one, as the other tests trust the stand-in


class VersionTest(unittest.TestCase):
    def test_every_place_has_the_same_version(self):
        project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(project["project"]["version"], VERSION)

    def test_only_three_plain_numbers_are_a_version(self):
        self.assertEqual(parse("10.2.0"), (10, 2, 0))
        self.assertGreater(parse("0.10.0"), parse("0.9.9"))
        for text in ("1.2", "1.2.3.4", "v1.2.3", "1.2.3-rc1", "1.2.3\n", " 1.2.3", "01.2.3", "1.2.-3", "1.2.99999",
                     "١.2.3", "", "1.2.3/../..", None, 1.2, ["1.2.3"]):
            with self.subTest(text), self.assertRaises(ValueError):
                parse(text)


class ReleaseTest(UpdateCase):
    def refuse(self, data, words="refused"):
        self.publish(data)
        with self.assertRaisesRegex(UpdateError, words):
            find_newer()

    def test_a_newer_release_is_found(self):
        self.publish(signed(describe()))
        release = find_newer()
        self.assertEqual(release.version, parse(NEWER))
        self.assertEqual(release.installers["windows"].url,
                         f"{trust.REPOSITORY}/releases/download/v9.0.1/Natterpad-Setup-9.0.1.exe")
        [(path, headers)] = self.github.requests
        self.assertEqual(path, LATEST)
        self.assertEqual(headers.pop("User-Agent"), "Natterpad")
        self.assertEqual(sorted(headers), ["Accept-Encoding", "Connection", "Host"], "nothing else is sent")

    def test_no_release_and_old_ones_are_no_update(self):
        self.assertIsNone(find_newer())
        for version in ("0.0.1", VERSION):
            self.publish(signed(describe(version)))
            self.assertIsNone(find_newer())

    def test_changed_or_wrongly_signed_releases_are_refused(self):
        good = signed(describe())
        payload = good.partition(b"\n")[2]
        self.refuse(good.replace(b"9.0.1", b"9.0.2"))
        self.refuse(good[:-1])
        self.refuse(good + b" ")
        self.refuse((b"0" if good[:1] != b"0" else b"1") + good[1:])
        self.refuse(signed(describe(), SigningKey.generate()))
        self.refuse(KEY.sign(payload).signature.hex().encode() + b"\n" + payload)  # signed for something else
        self.refuse(payload)
        self.refuse(b"")
        self.refuse(b"<html>sign in</html>\n")

    def test_damaged_descriptions_are_refused_even_if_signed(self):
        for change in ({"version": "9.0.1-rc1"}, {"version": None}, {"commit": "main"}, {"commit": "A" * 40},
                       {"installers": {}}, {"installers": []},
                       *({"installers": dict.fromkeys(INSTALLERS, {"size": size, "sha256": checksum})}
                         for size, checksum in ((-1, "a" * 64), (True, "a" * 64), ("9", "a" * 64), (2**40, "a" * 64),
                                                (9, "a" * 63), (9, None)))):
            with self.subTest(change):
                self.refuse(signed({**describe(), **change}), "damaged")
        self.refuse(signed([1]), "damaged")

    def test_a_spare_key_is_accepted_and_no_key_accepts_nothing(self):
        spare = SigningKey.generate()
        keys = (*trust.PUBLIC_KEYS, spare.verify_key.encode().hex())
        with mock.patch.object(trust, "PUBLIC_KEYS", keys):
            self.assertEqual(read(signed(describe(), spare)).version, parse(NEWER))
            self.assertEqual(read(signed(describe())).version, parse(NEWER))
        self.publish(signed(describe()))
        with mock.patch.object(trust, "PUBLIC_KEYS", ()):
            self.github.requests.clear()
            with self.assertRaisesRegex(UpdateError, "no key.*by hand, see https://"):
                find_newer()
        self.assertEqual(self.github.requests, [])

    def test_an_oversized_description_is_refused(self):
        self.refuse(b"x" * 20_000, "too large")

    def test_redirects_stay_on_known_hosts(self):
        self.github.answers["/moved"] = content(signed(describe()))
        self.github.answers[LATEST] = redirect(f"{trust.REPOSITORY}/moved")
        self.assertIsNotNone(find_newer())
        port = self.github.host.partition(":")[2]
        for url in ("https://example.com/", f"http://{self.github.host}/moved", f"https://127.0.0.1:{port}/moved",
                    f"https://{self.github.host}@example.com/", f"https://user@{self.github.host}/moved",
                    f"https://{self.github.host}.example.com/", "file:///etc/hostname", "//example.com/"):
            self.github.answers[LATEST] = redirect(url)
            with self.subTest(url), self.assertRaises(UpdateError):
                find_newer()
        self.github.answers[LATEST] = redirect(f"{trust.REPOSITORY}{LATEST}")
        with self.assertRaises(Unreachable):
            find_newer()

    def test_offline_errors_and_bad_certificates_are_no_answer(self):
        self.github.answers[LATEST] = lambda request: request.send_error(500)
        with self.assertRaises(Unreachable):
            find_newer()
        self.publish(signed(describe()))
        with mock.patch.object(download, "_context", CONTEXT), self.assertRaises(Unreachable):
            find_newer()  # the computer doesn't trust this server
        with mock.patch.object(trust, "REPOSITORY", "https://localhost:1"), \
                mock.patch.object(trust, "HOSTS", {"localhost:1"}), self.assertRaises(Unreachable):
            find_newer()

    def test_a_slow_drip_is_given_up(self):
        def drip(request):
            content(b"x", length=1000)(request)
            for _ in range(50):
                time.sleep(0.05)
                request.wfile.write(b"x")
                request.wfile.flush()
        self.github.answers[LATEST] = drip
        with mock.patch.object(download, "_SMALL_FILE_SECONDS", 0.3), self.assertRaisesRegex(Unreachable, "too long"):
            find_newer()

    def test_slow_headers_are_given_up(self):
        def drip(request):
            for _ in range(50):
                time.sleep(0.05)
                request.wfile.write(b"H")
                request.wfile.flush()
        self.github.answers[LATEST] = drip
        before = time.monotonic()
        with mock.patch.object(download, "_SMALL_FILE_SECONDS", 0.3), self.assertRaisesRegex(Unreachable, "too long"):
            find_newer()
        self.assertLess(time.monotonic() - before, 1.5)


class InstallerTest(UpdateCase):
    DATA = bytes(range(256)) * 1000

    def setUp(self):
        super().setUp()
        self.publish_installers(self.DATA)
        self.installer = find_newer().installers["windows"]
        self.path = self.installer.url.removeprefix(trust.REPOSITORY)

    def fetch(self):
        file = io.BytesIO()
        pieces = []
        save(self.installer, file, lambda: pieces.append(1))
        verify(self.installer, file)
        self.assertGreater(len(pieces), 1, "there are moments to wait for a phrase")
        return file.read()

    def test_the_right_file_is_accepted(self):
        self.assertEqual(self.fetch(), self.DATA)

    def test_wrong_files_are_refused(self):
        changed = self.DATA[:-1] + b"!"
        for answer, words in ((content(changed), "isn't the file"), (content(self.DATA + b"!"), "larger"),
                              (content(self.DATA[:-1]), "early"), (content(self.DATA[:5000], len(self.DATA)), "early"),
                              (redirect("https://example.com/"), "address")):
            self.github.answers[self.path] = answer
            with self.subTest(words), self.assertRaisesRegex(UpdateError, words):
                self.fetch()
        del self.github.answers[self.path]
        with self.assertRaises(Unreachable):
            self.fetch()

    def test_a_file_that_changes_after_the_download_is_refused(self):
        file = io.BytesIO()
        save(self.installer, file, lambda: None)
        file.seek(10)
        file.write(b"!")
        with self.assertRaises(UpdateError):
            verify(self.installer, file)


class AddressTest(unittest.TestCase):
    def test_the_shipped_addresses_are_githubs(self):
        self.assertTrue(trust.REPOSITORY.startswith("https://github.com/"))
        for host in trust.HOSTS:
            self.assertRegex(host, r"^(github\.com|[a-z-]+\.githubusercontent\.com)$")
        with self.assertRaises(UpdateError):
            fetch_small("http://github.com/", 1)

    def test_versions_print_as_they_are_written(self):
        self.assertEqual(str(Version(1, 20, 3)), "1.20.3")


if __name__ == "__main__":
    unittest.main()
