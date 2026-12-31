import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.support import backend  # noqa: F401
from burnglass import store


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        patch = mock.patch.dict(os.environ, {"HOME": folder.name, "XDG_DATA_HOME": ""})
        patch.start()
        self.addCleanup(patch.stop)
        os.environ.pop("CLAUDE_CONFIG_DIR", None)

    def test_places(self):
        self.assertEqual(store.data_dir(), self.home / ".local/share/burnglass")
        self.assertEqual(store.claude_dir(), self.home / ".claude")
        os.environ.update(XDG_DATA_HOME="relative", CLAUDE_CONFIG_DIR="/elsewhere")
        self.assertEqual(store.data_dir(), self.home / ".local/share/burnglass")
        self.assertEqual(store.claude_dir(), Path("/elsewhere"))
        os.environ["XDG_DATA_HOME"] = "/data"
        self.assertEqual(store.data_dir(), Path("/data/burnglass"))

    def test_write_then_read(self):
        self.assertIsNone(store.read_json("a.json"))
        store.write_json("a.json", {"n": 1})
        self.assertEqual(store.read_json("a.json"), {"n": 1})
        self.assertEqual(store.data_dir().stat().st_mode & 0o777, 0o700)
        self.assertEqual((store.data_dir() / "a.json").stat().st_mode & 0o777, 0o600)

    def test_the_lock_keeps_other_processes_out(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); from burnglass import store\n"
                "with store.locked('limits'): print('in')")

        def start():
            return subprocess.Popen([sys.executable, "-c", code, str(backend.CODE)],
                                    stdout=subprocess.PIPE, text=True)
        with store.locked("limits"):
            other = start()
            with self.assertRaises(subprocess.TimeoutExpired):
                other.wait(0.5)
        self.assertEqual(other.communicate(timeout=10)[0], "in\n")

    def test_a_failed_write_keeps_the_old_file(self):
        store.write_json("a.json", 1)
        with self.assertRaises(TypeError):
            store.write_json("a.json", {"bad": object()})
        self.assertEqual(store.read_json("a.json"), 1)
        self.assertEqual([p.name for p in store.data_dir().iterdir()], ["a.json"])
