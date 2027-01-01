import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tests.support import backend
from burnglass import archive, cli, cost, limits, sample, t3import, tokens
from burnglass.contract import (
    BurnglassError, Cost, DayUsage, LimitState, Meter, Problem, Reply, ScanResult, Tokens)
from burnglass.days import add_days, local_day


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
        self.assertTrue(docs["signed-out"]["limits"]["meters"])
        self.assertEqual([s for s, d in docs.items() if d["usage_today"] is None],
                         ["first-run", "unreadable"])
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


def use_empty_home(test):
    """Keeps the tests away from the logs and the archive of whoever runs them."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    patch = mock.patch.dict(os.environ, {"HOME": folder.name, "XDG_DATA_HOME": folder.name,
                                         "CLAUDE_CONFIG_DIR": folder.name})
    patch.start()
    test.addCleanup(patch.stop)


class FailureTest(unittest.TestCase):
    def setUp(self):
        use_empty_home(self)

    def test_a_failed_scan_leaves_the_rest(self):
        for error, code in ((BurnglassError("tokens", "log_unreadable", "No."), "log_unreadable"),
                            (RuntimeError("private words"), "internal")):
            with self.subTest(code), mock.patch.object(tokens, "scan", side_effect=error):
                exit_code, doc = run("scan")
                self.assertEqual(exit_code, 0)
                self.assertEqual([(p["source"], p["code"]) for p in doc["command_problems"]],
                                 [("tokens", code)])
                self.assertIn("limits", doc)
                self.assertNotIn("private", json.dumps(doc))

    def test_unreadable_limits_leave_the_rest(self):
        rows = [DayUsage(local_day(time.time()), "m", Tokens(output=5), 1)]
        for error in (BurnglassError("limits", "limits_unreadable", "No."), ValueError("private")):
            with self.subTest(error), mock.patch.object(limits, "load", side_effect=error), \
                    mock.patch.object(cost, "price_table", side_effect=error), \
                    mock.patch.object(archive, "daily", return_value=rows):
                code, doc = run("history")
                self.assertEqual(code, 0)
                self.assertEqual(doc["limits"]["status"], "failed")
                self.assertEqual(doc["history"]["periods"]["30d"]["tokens"]["total"], 5)
                self.assertIn("limits", [p["source"] for p in doc["problems"]])
                self.assertNotIn("private", json.dumps(doc))

    def test_an_unreadable_archive_is_not_a_first_run(self):
        error = BurnglassError("archive", "archive_unreadable", "No.")
        with mock.patch.object(archive, "daily", side_effect=error):
            code, doc = run("history")
        self.assertEqual((code, doc["setup"]), (0, "ready"))
        self.assertIsNone(doc["usage_today"])
        self.assertIsNone(doc["history"])
        self.assertIn("archive_unreadable", [p["code"] for p in doc["problems"]])

    def test_nothing_scanned_is_not_known(self):
        with mock.patch.object(archive, "daily", return_value=None):
            doc = run("history")[1]
        self.assertEqual((doc["setup"], doc["usage_today"], doc["history"]), ("first_run", None, None))

    def test_a_bug_still_prints_json_and_leaks_nothing(self):
        with mock.patch.object(cli, "document", side_effect=RuntimeError("private words")):
            code, doc = run("scan")
        self.assertEqual((code, doc["problems"][0]["code"]), (1, "internal"))
        self.assertNotIn("private", json.dumps(doc))

    def test_old_python_says_so(self):
        code = ("import runpy, sys; sys.version_info = (3, 10, 0); "
                "runpy.run_path(sys.argv[1], run_name='__main__')")
        done = subprocess.run([sys.executable, "-c", code, backend.CODE / "main.py"],
                              capture_output=True, text=True)
        self.assertEqual(done.returncode, 1)
        doc = json.loads(done.stdout)
        self.assertEqual((doc["contract"], doc["problems"][0]["code"]), (1, "python_old"))

    def test_the_script_itself(self):
        for args, code in ((["history"], 0), (["nonsense"], 2), (["snapshot", "--now", "1"], 2)):
            done = subprocess.run([sys.executable, backend.CODE / "main.py", *args],
                                  capture_output=True, text=True, cwd="/")
            self.assertEqual(done.returncode, code, done.stderr)
        # The last two are wrong commands. The first one printed a document.
        done = subprocess.run([sys.executable, backend.CODE / "main.py", "history"],
                              capture_output=True, text=True, cwd="/")
        self.assertEqual(json.loads(done.stdout)["command"], "history")


class WiringTest(unittest.TestCase):
    """That each command passes on what the modules give, with stand-ins for the modules."""

    def patch(self, module, name, **how):
        patch = mock.patch.object(module, name, **how)
        self.addCleanup(patch.stop)
        return patch.start()

    def setUp(self):
        use_empty_home(self)
        self.patch(limits, "load", return_value=LimitState())
        self.today = local_day(time.time())

    def test_scan_saves_what_it_read(self):
        reply = Reply("k", self.today, "m", Tokens(1))
        small = Problem("tokens", "log_unreadable", "One.")
        self.patch(archive, "load_marks", return_value={"old": 1})
        scan = self.patch(tokens, "scan", return_value=ScanResult((reply,), {"new": 2}, (small,)))
        add = self.patch(archive, "add")
        doc = run("scan")[1]
        self.assertEqual(scan.call_args.args[1], {"old": 1})
        add.assert_called_once_with((reply,), {"new": 2})
        self.assertEqual(doc["command_problems"], [small.as_dict()])

    def test_limits_passes_the_options_and_the_state(self):
        state = LimitState(True, True, "max", "ok", 5, 6, (Meter("session", 12, None),))
        refresh = self.patch(limits, "refresh", return_value=state)
        doc = run("limits", "--interval", "600", "--opened")[1]
        self.assertEqual(refresh.call_args.args[1:], (600, True, False))
        self.assertEqual(doc["limits"]["meters"][0]["percent"], 12)
        run("limits", "--force")
        self.assertEqual(refresh.call_args.args[1:], (300, False, True))

    def test_a_crash_while_reading_keeps_the_last_good_reading(self):
        good = LimitState(True, True, "max", "ok", 5, 6, (Meter("session", 12, None),))
        self.patch(limits, "load", return_value=good)
        self.patch(limits, "refresh", side_effect=OSError("private"))
        code, doc = run("limits")
        self.assertEqual((code, doc["limits"]["status"], len(doc["limits"]["meters"])), (0, "ok", 1))
        self.assertEqual([(p["source"], p["code"]) for p in doc["command_problems"]],
                         [("limits", "internal")])
        self.assertEqual(doc["problems"], [])

    def test_only_limits_asks_claude(self):
        refresh = self.patch(limits, "refresh")
        for command in ("snapshot", "scan", "history", "import-t3"):
            run(command)
        refresh.assert_not_called()

    def test_import_result(self):
        result = {"days_added": 3, "first_day": "2026-12-01", "last_day": "2026-12-03"}
        self.patch(t3import, "import_history", return_value=result)
        self.assertEqual(run("import-t3")[1]["import"], result)

    def test_rows_and_prices_and_impossible_days(self):
        def day(back, tokens):
            return DayUsage(add_days(self.today, -back), "m", Tokens(output=tokens), 1)
        self.patch(archive, "daily", return_value=[
            DayUsage("1970-01-01", "m", Tokens(output=1000), 1), day(1, 20), day(0, 3), day(-9, 500)])
        self.patch(cost, "cost_of", side_effect=lambda model, t, when, band: Cost(t.output * 2.0, 0))
        self.patch(cost, "price_table", return_value={"date": "2027-01-01", "source": "x"})
        doc = run("history")[1]
        self.assertEqual(doc["usage_today"]["cost"]["usd"], 6)
        self.assertEqual(len(doc["history"]["days"]), 2)
        self.assertEqual(doc["history"]["periods"]["all"]["tokens"]["total"], 23)
        self.assertEqual(doc["history"]["prices"]["source"], "x")
