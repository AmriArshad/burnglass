"""With a stand-in for systemd-run. docs/plan.md says how the real one was checked."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests.support import backend  # noqa: F401
from burnglass import scope

# Notes its own words, does `first`, and then becomes the program, as the real one does.
SYSTEMD_RUN = """#!/bin/sh
printf '%s\\n' "$@" > "{notes}/words"
{first}
while [ "$1" != -- ]; do shift; done
shift
exec "$@"
"""
PROGRAM = """
import json, os, sys
open(os.environ["RUNS"], "a").write("x")
print(json.dumps({"words": sys.argv[1:], "cwd": os.getcwd(), "stdin": sys.stdin.read(),
                  "own": os.environ["OWN"], "pid": os.getpid(), "session": os.getsid(0)}))
sys.exit(7)
"""
WORDS = ["a b", "$HOME", "%n", "'", '"', ""]


class ScopeTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.notes = Path(folder.name)
        self.runs = self.notes / "runs"
        for patch in (mock.patch.dict(os.environ, {"PATH": str(self.notes)}),
                      mock.patch.object(scope, "SYSTEMD", self.notes),
                      mock.patch.object(scope, "START_SECONDS", 5)):
            patch.start()
            self.addCleanup(patch.stop)

    def systemd_run(self, first=""):
        program = self.notes / "systemd-run"
        program.write_text(SYSTEMD_RUN.format(notes=self.notes, first=first))
        program.chmod(0o755)

    def start(self):
        """Starts the program, and checks all that must be the same with and without a scope."""
        process = scope.start(
            [sys.executable, "-c", PROGRAM, *WORDS], "Made-up words", cwd="/",
            env=os.environ | {"RUNS": str(self.runs), "OWN": "one\ntwo"}, stdout=subprocess.PIPE)
        said = json.loads(process.communicate(timeout=10)[0])  # and nothing else was printed
        self.assertEqual(said, {"words": WORDS, "cwd": "/", "stdin": "", "own": "one\ntwo",
                                "pid": process.pid, "session": process.pid})
        self.assertEqual(process.returncode, 7)
        self.assertEqual(self.runs.read_text(), "x")  # once

    def used(self):
        return (self.notes / "words").exists()

    def test_a_scope(self):
        self.systemd_run()
        self.start()
        words = (self.notes / "words").read_text().splitlines()
        words = words[:words.index("--")]
        for word in ("--user", "--scope", "--collect", "--expand-environment=no",
                     "--description=Made-up words"):
            self.assertIn(word, words)

    def test_no_systemd(self):
        self.start()  # the command is missing
        self.runs.unlink()
        self.systemd_run()
        with mock.patch.object(scope, "SYSTEMD", self.notes / "nothing"):
            self.start()
        self.assertFalse(self.used())

    def test_systemd_run_fails(self):
        for first in ("echo no bus; exit 1", "exit 0", "kill -9 $$"):
            with self.subTest(first):
                self.runs.unlink(missing_ok=True)
                self.systemd_run(first)
                self.start()
                self.assertTrue(self.used())

    def test_systemd_run_cannot_be_started(self):
        self.systemd_run()
        (self.notes / "systemd-run").write_text("#!/nowhere/sh\n")
        self.start()

    def test_systemd_run_takes_too_long(self):
        self.systemd_run(f"/bin/sleep 1; : > {self.notes}/late")
        with mock.patch.object(scope, "START_SECONDS", 0.3):
            self.start()
        time.sleep(1.2)
        self.assertFalse((self.notes / "late").exists())  # the slow one was ended
        self.assertEqual(self.runs.read_text(), "x")

    def test_without_an_answer_the_program_does_not_start(self):
        """Burnglass can be stopped just before it answers."""
        ours, theirs = socket.socketpair()
        with theirs:
            process = subprocess.Popen(
                ["/bin/sh", "-c", scope._DOORKEEPER, "sh", "/bin/echo", "started"],
                stdin=theirs, stdout=subprocess.PIPE)
        with ours:
            self.assertEqual(ours.recv(100), b"ready\n")
        self.assertEqual(process.communicate(timeout=10)[0], b"")
