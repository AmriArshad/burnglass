import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.support import backend
from burnglass import cli, limits, sample, tokens
from burnglass.contract import BurnglassError


def run(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = cli.main(args)
    return code, json.loads(out.getvalue())


class SampleTest(unittest.TestCase):
    def test_each_state_shows_what_its_name_says(self):
        docs = {state: run("snapshot", "--sample", state)[1] for state in sample.STATES}
        for state, doc in docs.items():
            self.assertEqual(doc["sample"], state)
        self.assertEqual({s: d["setup"] for s, d in docs.items() if d["setup"] != "ready"}, {
            "first-run": "first_run", "claude-missing": "claude_missing", "signed-out": "signed_out"})

        def levels(state):
            return {m["level"] for m in docs[state]["limits"]["meters"]}
        self.assertEqual(levels("normal"), {"normal"})
        self.assertEqual(levels("near"), {"near", "normal"})
        self.assertEqual(levels("reached"), {"reached", "normal"})
        old = docs["stale"]
        self.assertLess(old["limits"]["stale_at"], old["generated_at"])
        self.assertLess(old["limits"]["meters"][0]["resets_at"], old["generated_at"])
        self.assertEqual(old["problems"][0]["code"], "claude_timeout")
        self.assertGreater(docs["normal"]["limits"]["stale_at"], docs["normal"]["generated_at"])
        self.assertEqual(docs["no-plan"]["limits"]["status"], "no_plan")
        self.assertTrue(docs["no-price"]["usage_today"]["cost"]["partial"])
        self.assertFalse(docs["normal"]["usage_today"]["cost"]["partial"])

    def test_same_document_every_time(self):
        self.assertEqual(run("history", "--sample", "normal"), run("history", "--sample", "normal"))

    def test_history_adds_up(self):
        history = run("history", "--sample", "no-price")[1]["history"]
        for name, count in {"30d": 30, "90d": 90, "365d": 365, "all": None}.items():
            days = history["days"][-count:] if count else history["days"]
            period = history["periods"][name]
            self.assertEqual(period["from"], days[0]["day"])
            self.assertEqual(period["tokens"]["total"], sum(d["tokens"]["total"] for d in days))
            self.assertEqual(period["tokens"]["total"],
                             sum(m["tokens"]["total"] for m in period["models"]))

    def test_reads_and_writes_nothing(self):
        with mock.patch.object(tokens, "scan", side_effect=AssertionError), \
                mock.patch.object(limits, "refresh", side_effect=AssertionError), \
                mock.patch.object(limits, "load", side_effect=AssertionError):
            for command in cli.COMMANDS:
                self.assertEqual(run(command, "--sample", "normal")[0], 0)


class FailureTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.dict(os.environ, {"HOME": folder.name, "XDG_DATA_HOME": folder.name})
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_known_failure_is_a_problem_in_a_full_document(self):
        error = BurnglassError("tokens", "log_unreadable", "No.")
        with mock.patch.object(tokens, "scan", side_effect=error):
            code, doc = run("scan")
        self.assertEqual(code, 0)
        self.assertIn({"source": "tokens", "code": "log_unreadable", "message": "No."}, doc["problems"])
        self.assertIn("limits", doc)

    def test_a_bug_still_prints_json_and_leaks_nothing(self):
        with mock.patch.object(tokens, "scan", side_effect=RuntimeError("private words")):
            code, doc = run("scan")
        self.assertEqual((code, doc["problems"][0]["code"]), (1, "internal"))
        self.assertNotIn("private", json.dumps(doc))

    def test_the_script_itself(self):
        for args, code in ((["history"], 0), (["nonsense"], 2), (["snapshot", "--now", "1"], 2)):
            done = subprocess.run([sys.executable, backend.CODE / "main.py", *args],
                                  capture_output=True, text=True, cwd="/")
            self.assertEqual(done.returncode, code, done.stderr)
        # The last two are wrong commands. The first one printed a document.
        done = subprocess.run([sys.executable, backend.CODE / "main.py", "history"],
                              capture_output=True, text=True, cwd="/")
        self.assertEqual(json.loads(done.stdout)["command"], "history")
