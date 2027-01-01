"""Plants personal data in a scratch repo. Each value is joined here, so that the scanner does
not find it in this file."""

import subprocess
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import scan_personal as scan  # noqa: E402

PLANTED = {
    "home path": ["/ho" + "me/jane/x", "/Use" + "rs/jane", "C:\\Use" + "rs\\jane", " /ro" + "ot/.x",
                  "projects/-ho" + "me-jane-shop/a.jsonl", "-Use" + "rs-jane-shop", "C--Use" + "rs-jane-shop",
                  "/run/me" + "dia/jane/disk", "-run-me" + "dia-jane-disk"],
    "email address": ["jane.doe" + "@mail.test-domain.nl"],
    "computer name": ["janes-laptop" + ".local", "jane@" + "desktop:~$ ls"],
    "private address": ["192.168" + ".1.20"],
    "token": ["sk-" + "ant-oat01-" + "a1" * 12, "gh" + "p_" + "a1" * 18, "eyJ" + "a1" * 10 + "." + "b2" * 10,
              '"accessToken": "' + "a1" * 12 + '"', "-----BEGIN " + "OPENSSH PRIVATE KEY-----"],
    "session link": ["https://claude.ai/" + "code/session_x", "https://claude.ai/" + "chat/0a1b2c3d-0000",
                     "sess" + "ion_01" + "AbCd" * 5],
}
HARMLESS = [
    "~/.local/share/burnglass", "/home/user/x", "$HOME/.claude", "someone@example.com",
    scan._NOREPLY, "org.kde.plasma.plasma5support 2.0", "sk-short", "\"cache_read_input_tokens\": 1234",
    "resolve(p).local/share", "version 10.2.1", "kwin@6.7: fine",
    "projects/-home-user-shop", "-made-up-project", "container/home-in", "--home-dir x", "small-home-page",
    "/run/media/user/disk", "--no-session-persistence", "session_persistence_off", "session_thisNameHasNoNumber",
    "https://claude.ai/code", "12345+jane@users.noreply.github.com",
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

    def test_each_name_of_the_same_content(self):
        (self.root / "a.txt").write_text("same")
        (self.root / PLANTED["email address"][0]).write_text("same")
        self.commit("two names")
        self.assertEqual(len(scan.scan_history(self.root)), 1)
        self.git("rm", "-q", PLANTED["email address"][0])
        self.commit("remove one")
        found = scan.scan_history(self.root)
        self.assertEqual([x.split(": ")[1] for x in found], ["email address in the name"])

    def test_notes_in_a_picture(self):
        words = PLANTED["email address"][0].encode()

        def picture(kind, note):
            def chunk(kind, data):
                return len(data).to_bytes(4) + kind + data + zlib.crc32(kind + data).to_bytes(4)
            return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", bytes(13)) + chunk(kind, note)
                    + chunk(b"IDAT", words) + chunk(b"IEND", b""))
        packed = zlib.compress(words)
        for name, kind, note in (
            ("plain", b"tEXt", b"Author\0" + words),
            ("packed", b"zTXt", b"Author\0\0" + packed),
            ("unicode", b"iTXt", b"Author\0\0\0en\0Auteur\0" + words),
            ("unicode, no language", b"iTXt", b"Author\0\0\0\0\0" + words),
            ("unicode, packed", b"iTXt", b"Author\0\1\0en\0Auteur\0" + packed),
        ):
            with self.subTest(name):
                self.assertEqual(scan.find(picture(kind, note)), [(1, "email address")])
        # The picture itself is noise, and broken notes are no reason to stop.
        self.assertEqual(scan.find(picture(b"tEXt", b"Author\0nobody")), [])
        self.assertEqual(scan.find(picture(b"zTXt", b"Author\0\0broken")), [])

    def test_commit_message(self):
        self.commit("note\n\nCo-Authored" + "-By: x")
        self.commit(PLANTED["session link"][0])
        text = "\n".join(scan.scan_history(self.root))
        for part in ("Co-Authored", "session link"):
            self.assertIn(part, text)

    def test_identity(self):
        real, hidden = "someone@example.com", "12345+jane@users.noreply.github.com"
        for name, address, role, wrong in (
            ("Jane", hidden, "author", None),
            ("jane", "jane@users.noreply.github.com", "committer", None),
            ("dependabot[bot]", "1+dependabot[bot]@users.noreply.github.com", "author", None),
            ("Amri", scan._NOREPLY, "author", None),
            ("GitHub", "noreply@github.com", "committer", None),
            ("GitHub", "noreply@github.com", "author", "real one"),
            ("Jane", real, "author", "real one"),
            ("Jane", real, "committer", "real one"),
            ("Jane", "", "author", "real one"),
            ("Jane", real + hidden, "author", "real one"),
            ("Jane", hidden + ".example.com", "author", "real one"),
            ("AmriArshad", real, "author", "real one"),
            ("AmriArshad", hidden, "author", "identity for the owner"),
            ("amri", scan._NOREPLY, "author", "identity for the owner"),
            ("A Real Name", scan._NOREPLY, "author", "identity for the owner"),
            (PLANTED["email address"][0], hidden, "author", "email address"),
        ):
            with self.subTest((name, address, role)):
                found = list(scan.check_person(name, address, role))
                self.assertEqual(len(found), 1 if wrong else 0, found)
                self.assertIn(wrong or "", "".join(found))
                self.assertNotIn(address or "-", "".join(found))

    def run_scan(self):
        return subprocess.run([sys.executable, ROOT / "scripts" / "scan_personal.py", self.root],
                              capture_output=True, text=True)

    def test_a_contributor(self):
        self.commit("one", "Jane", "12345+jane@users.noreply.github.com")
        self.assertEqual(self.run_scan().returncode, 0)
        self.commit("two", "Jane", "jane@example.com")
        done = self.run_scan()
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout.count("may be a real one"), 2)  # author and committer
        self.assertIn('git config user.email "NUMBER+NAME@users.noreply.github.com"', done.stdout)

    def test_tags(self):
        self.git("tag", "light")
        def tag(name, message, address=scan._NOREPLY):
            self.git("-c", "user.name=AmriArshad", "-c", f"user.email={address}", "-c",
                     "tag.gpgsign=false", "tag", "-a", name, "-m", message)
        tag("good", "First")
        self.assertEqual(scan.scan_tags(self.root), [])
        tag("words", "First\n\nsee " + PLANTED["home path"][0])
        tag("person", "First", "someone@example.com")
        self.assertEqual(scan.scan_tags(self.root), [
            "tag person: the tagger's address may be a real one",
            "tag words, message line 3: home path"])
        self.assertEqual(self.run_scan().returncode, 1)

    def test_exit_code(self):
        self.assertEqual(self.run_scan().returncode, 0)
        (self.root / "a.txt").write_text(PLANTED["home path"][0])
        self.assertEqual(self.run_scan().returncode, 1)
