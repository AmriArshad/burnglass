"""Plants personal data in a scratch repo. Each value is joined here, so that the scanner does
not find it in this file."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import scan_personal as scan  # noqa: E402

PLANTED = {
    "home path": ["/ho" + "me/jane/x", "/Use" + "rs/jane", "C:\\Use" + "rs\\jane", " /ro" + "ot/.x"],
    "email address": ["jane.doe" + "@mail.test-domain.nl"],
    "computer name": ["janes-laptop" + ".local", "jane@" + "desktop:~$ ls"],
    "private address": ["192.168" + ".1.20"],
    "token": ["sk-" + "ant-oat01-" + "a1" * 12, "gh" + "p_" + "a1" * 18, "eyJ" + "a1" * 10 + "." + "b2" * 10,
              '"accessToken": "' + "a1" * 12 + '"', "-----BEGIN " + "OPENSSH PRIVATE KEY-----"],
    "session link": ["https://claude.ai/" + "code/session_x"],
}
HARMLESS = [
    "~/.local/share/burnglass", "/home/user/x", "$HOME/.claude", "someone@example.com",
    scan._NOREPLY, "org.kde.plasma.plasma5support 2.0", "sk-short", "\"cache_read_input_tokens\": 1234",
    "resolve(p).local/share", "version 10.2.1", "kwin@6.7: fine",
]


class ScanTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q")
        self.commit("start")

    def git(self, *args):
        subprocess.run(["git", "-C", self.root, *args], check=True, capture_output=True)

    def commit(self, message, name="AmriArshad", email=scan._NOREPLY):
        self.git("add", "-A")
        self.git("-c", f"user.name={name}", "-c", f"user.email={email}", "-c", "commit.gpgsign=false",
                 "commit", "-q", "--allow-empty", "-m", message)

    def test_each_kind_is_found(self):
        for kind, values in PLANTED.items():
            for value in values:
                with self.subTest(value):
                    self.assertIn((2, kind), scan.find(b"first\nsee " + value.encode() + b" there"))

    def test_harmless_text_passes(self):
        for text in HARMLESS:
            with self.subTest(text):
                self.assertEqual(scan.find(text.encode()), [])

    def test_clean_repo(self):
        self.assertEqual(scan.scan_files(self.root) + scan.scan_history(self.root), [])

    def test_new_file_and_file_name(self):
        (self.root / "new.txt").write_text(PLANTED["home path"][0])
        self.assertEqual(scan.scan_files(self.root), ["new.txt:1: home path"])
        (self.root / "new.txt").rename(self.root / PLANTED["email address"][0])
        self.assertIn("email address", scan.scan_files(self.root)[0])

    def test_deleted_file_is_found_in_history(self):
        path = self.root / "a.txt"
        path.write_text(PLANTED["token"][0])
        self.commit("add")
        path.unlink()
        self.commit("remove")
        self.assertEqual(scan.scan_files(self.root), [])
        found = scan.scan_history(self.root)
        self.assertEqual(len(found), 1)
        self.assertRegex(found[0], r"^history, a\.txt .*: token$")
        self.assertNotIn(PLANTED["token"][0], found[0])

    def test_commit_message_and_identity(self):
        self.commit("note\n\nCo-Authored" + "-By: x")
        self.commit(PLANTED["session link"][0])
        self.commit("x", email="someone@example.com")
        text = "\n".join(scan.scan_history(self.root))
        for part in ("Co-Authored", "session link", "identity"):
            self.assertIn(part, text)

    def test_exit_code(self):
        def run():
            return subprocess.run([sys.executable, ROOT / "scripts" / "scan_personal.py", self.root],
                                  capture_output=True).returncode
        self.assertEqual(run(), 0)
        (self.root / "a.txt").write_text(PLANTED["home path"][0])
        self.assertEqual(run(), 1)
