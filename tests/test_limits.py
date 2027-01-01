import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

from tests.support import backend
from tests.support.fake_claude import (
    SIGNED_OUT, FakeClaude, alive, limits as answer, row, signed_in, usage)
from tests.support.signals import normal_signals
from burnglass import cli, limits, scope, store
from burnglass.contract import BurnglassError, LimitState

NOW = 1799928000  # 14 January 2027
RESET = 1799933580  # 13:33 UTC that day, as in fake_claude.row()


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "home"
        self.notes = Path(folder.name) / "notes"
        self.notes.mkdir()
        clean = {"HOME": str(self.home), "PATH": "/nowhere:relative"}
        for patch in (mock.patch.dict(os.environ, clean, clear=True),
                      # The computer that runs the tests can have a real `claude`.
                      mock.patch.object(limits, "SYSTEM_FOLDERS", ()),
                      # It can also run systemd; tests/test_scope.py has that part.
                      mock.patch.object(scope, "SYSTEMD", self.notes / "nothing")):
            patch.start()
            self.addCleanup(patch.stop)

    def install(self, where=".local/bin"):
        self.claude = FakeClaude(self.home / where, self.notes)
        return self.claude

    def refresh(self, now=NOW, interval=300, opened=False, force=False):
        state = limits.refresh(now, interval, opened, force)
        self.assertEqual(limits.load(now), state)  # what is returned is what is saved
        return state

    def codes(self, state):
        return [p.code for p in state.problems]


class ReadingTest(Base):
    def test_nothing_was_tried(self):
        self.assertEqual(limits.load(NOW), LimitState())

    def test_a_good_reading(self):
        self.install().tell(answer(
            row(percent=42.5, is_active=True),
            row("weekly_scoped", 97, severity="critical", resets_at=None,
                scope={"model": {"display_name": "Opus"}, "surface": None}),
            row("weekly_new", 0, group="weekly", scope={"surface": {"display_name": "Desk"}})))
        state = self.refresh()
        self.assertEqual((state.installed, state.signed_in, state.plan, state.status),
                         (True, True, "max", "ok"))
        self.assertEqual((state.read_at, state.next_try_at, state.problems), (NOW, NOW + 300, ()))
        first, second, third = state.meters
        self.assertEqual((first.kind, first.percent, first.resets_at, first.active, first.scope),
                         ("session", 42.5, RESET, True, None))
        self.assertEqual((second.scope, second.severity, second.resets_at, second.group),
                         ("Opus", "critical", None, "weekly"))
        self.assertEqual((third.kind, third.scope, third.percent), ("weekly_new", "Desk", 0))

    def test_how_claude_is_called(self):
        claude = self.install()
        self.refresh()
        reading, status = claude.calls
        self.assertEqual(status["args"][-3:], ["auth", "status", "--json"])
        self.assertEqual(reading["args"][:2], ["-p", "/usage"])
        for flag in ("--safe-mode", "--no-session-persistence", "--strict-mcp-config"):
            self.assertIn(flag, reading["args"])
        self.assertIn("--setting-sources user", " ".join(reading["args"]))
        for call in claude.calls:
            self.assertEqual((call["files"], call["mode"], call["stdin"]), ([], 0o700, ""))
            self.assertTrue(call["cwd"].startswith(str(store.data_dir())))
            self.assertEqual(call["env"]["DISABLE_AUTOUPDATER"], "1")
            self.assertTrue(call["env"]["PATH"].startswith(str(claude.program.parent)))

    def test_the_folder_is_empty_also_after_a_crash(self):
        self.install()
        left = store.data_dir() / "empty"
        left.mkdir(parents=True)
        (left / "CLAUDE.md").write_text("x")
        self.refresh()
        self.assertEqual(self.claude.calls[0]["files"], [])
        self.assertFalse(left.exists())

    def test_nothing_personal_is_saved_or_printed(self):
        self.install().tell(usage({"rate_limits": {"limits": [row()]}}, text="secret-project"))
        self.refresh()
        seen = json.dumps(cli.run(cli._parser().parse_args(["snapshot"])))
        for file in store.data_dir().iterdir():
            seen += file.read_text()
        self.assertIn("weekly" if "weekly" in seen else "session", seen)
        for word in ("example.com", "Made-up Org", "secret-project"):
            self.assertNotIn(word, seen)

    def test_a_plan_name_that_looks_wrong_is_dropped(self):
        self.install().tell(auth=signed_in(plan="someone@example.com"))
        self.assertIsNone(self.refresh().plan)


class FindingTest(Base):
    def test_usual_places(self):
        self.assertIsNone(limits.find_claude())
        for place in (".nvm/versions/node/v9.1.0/bin", ".nvm/versions/node/v22.3.0/bin",
                      ".npm-global/bin", ".claude/local", ".local/bin"):
            with self.subTest(place):  # each one wins over those before it
                program = self.install(place).program
                self.assertEqual(limits.find_claude(), str(program))

    def test_path_wins_and_only_programs_count(self):
        self.install()
        other = self.home / "other"
        other.mkdir()
        os.environ["PATH"] = str(other)
        (other / "claude").write_text("not a program")
        self.assertEqual(limits.find_claude(), str(self.claude.program))
        (other / "claude").chmod(0o755)
        self.assertEqual(limits.find_claude(), str(other / "claude"))

    def test_a_relative_path_entry_is_not_used(self):
        self.install("work")
        os.environ["PATH"] = "work"
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(self.home)
        self.assertIsNone(limits.find_claude())


class EnvironmentTest(Base):
    def setUp(self):
        super().setUp()
        self.install()
        os.environ["ANTHROPIC_API_KEY"] = "made-up"

    def test_a_key_does_not_hide_the_plan(self):
        self.assertEqual(self.refresh().status, "ok")
        for call in self.claude.calls:
            self.assertNotIn("ANTHROPIC_API_KEY", call["env"])

    def test_a_key_alone_has_no_plan(self):
        auth = SIGNED_OUT | {"only_without_key": True, "with_key": signed_in(None, "api_key")}
        self.claude.tell(usage(), auth)
        state = self.refresh()
        self.assertEqual(self.claude.order, ["usage", "status", "status"])
        self.assertEqual((state.status, state.signed_in, self.codes(state)), ("no_plan", True, []))
        self.assertIn("ANTHROPIC_API_KEY", self.claude.calls[-1]["env"])

    def test_a_gateway_keeps_its_key(self):
        os.environ["ANTHROPIC_BASE_URL"] = "https://gateway.example.com"
        self.refresh()
        self.assertEqual(["ANTHROPIC_API_KEY" in c["env"] for c in self.claude.calls], [True] * 2)

    def test_other_settings_go_through(self):
        os.environ.update(HTTPS_PROXY="http://proxy.example.com", CLAUDE_CONFIG_DIR="/made-up")
        self.refresh()
        self.assertEqual(self.claude.calls[0]["env"]["HTTPS_PROXY"], "http://proxy.example.com")
        for call in self.claude.calls:
            self.assertEqual(call["env"]["CLAUDE_CONFIG_DIR"], "/made-up")


class FailureTest(Base):
    """After one good reading, each kind of failure."""

    def setUp(self):
        super().setUp()
        self.install()
        self.good = self.refresh()

    def fails(self, code, **known):
        state = self.refresh(NOW + 300)
        self.assertEqual((state.status, self.codes(state)), ("failed", [code]))
        self.assertEqual((state.meters, state.read_at), (self.good.meters, NOW))
        self.assertEqual(state.next_try_at, NOW + 600)
        for name, value in known.items():
            self.assertEqual(getattr(state, name), value, name)
        return state

    def test_removed(self):
        self.claude.program.unlink()
        self.fails("claude_missing", installed=False, signed_in=None, plan=None)

    def test_signed_out(self):
        self.claude.tell(usage(), SIGNED_OUT)
        self.fails("signed_out", installed=True, signed_in=False, plan=None)

    def test_cannot_be_started(self):
        self.claude.program.write_bytes(b"\x00\x01 not a program")
        self.fails("claude_failed", installed=True, signed_in=True, plan="max")

    def test_no_usable_answer(self):
        for story, code in (
            ({"text": "", "code": 1}, "claude_failed"),
            ({"text": ""}, "claude_failed"),
            ({"text": "\x00\xff{[}\nnull\n[1]\n\"x\"\n" + "[" * 100_000}, "claude_failed"),
            (usage(is_error=True), "claude_failed"),
            (usage() | {"code": 1}, "claude_failed"),
            (usage(), "no_report"),  # there is a plan, so limits were expected
            (usage({"rate_limits": None}), "no_report"),
            (usage({"rate_limits": {"limits": None}}), "no_report"),
            (usage({"rate_limits": {"limits": "many"}}), "no_report"),
            (usage({"rate_limits": [1]}), "no_report"),
            (usage("words"), "no_report"),
            (answer(None, 5, {}, row(percent="42")), "no_report"),
            (usage({"rate_limits": None}, text="rate limited until 3:14am"), "rate_limited"),
        ):
            with self.subTest(story["text"][:300]):
                store.write_json(limits.FILE, self.saved_good)
                self.claude.tell(story)
                self.fails(code, installed=True, signed_in=True, plan="max")

    @property
    def saved_good(self):
        return {"version": 1, "tried_at": NOW, "failures": 0, "plan_at": NOW,
                "state": limits.asdict(self.good)}

    def test_old_percentages_in_the_text_are_not_a_reading(self):
        """As the real command does it when the server does not answer."""
        self.claude.tell(usage({"rate_limits": {"limits": None}},
                               text="Current session: 99% used"))
        self.assertEqual(self.fails("no_report").meters[0].percent, 42)

    def test_a_sign_in_check_without_an_answer(self):
        self.claude.tell(usage(), {"text": "nonsense"})
        self.fails("no_report", signed_in=None)  # and not no_plan, which would be a guess
        self.claude.tell(auth={"text": "nonsense"})
        state = self.refresh(NOW + 600)
        self.assertEqual((state.status, state.signed_in, state.plan), ("ok", True, None))

    def test_an_answer_from_a_model_is_not_repeated_soon(self):
        self.claude.tell(usage(turns=1))
        state = self.refresh(NOW + 300)
        self.assertEqual((self.codes(state), state.next_try_at),
                         (["claude_failed"], NOW + 300 + 3600))

    def test_too_old(self):
        for text, version in ((usage(version="2.1.272"), "9.9.9"),  # it said so itself
                              ({"text": "", "code": 1}, "2.1.168")):  # no --safe-mode
            with self.subTest(version):
                store.write_json(limits.FILE, self.saved_good)
                self.claude.tell(text, version=version)
                before = len(self.claude.calls)
                state = self.fails("claude_old", installed=True)
                self.assertIn("2.1.273", state.problems[0].message)
                self.assertNotIn("status", self.claude.order[before:])
        for call in self.claude.calls:
            if "/usage" in call["args"]:
                self.assertIn("--safe-mode", call["args"])

    def test_not_too_old(self):
        for version in ("2.1.273", "2.2.0", "10.0.0", "new", None):
            with self.subTest(version):
                store.write_json(limits.FILE, self.saved_good)
                self.claude.tell(usage(version=version), version=version or "unknown")
                self.fails("no_report")

    def test_a_plan_that_ended_clears_the_meters(self):
        self.claude.tell(usage(), signed_in(plan=None))
        state = self.refresh(NOW + 300)
        self.assertEqual((state.status, state.meters, state.read_at, state.problems),
                         ("no_plan", (), None, ()))
        self.assertEqual(state.next_try_at, NOW + 600)

    def test_a_plan_report_without_rows_is_a_failure_also_without_a_plan_name(self):
        self.claude.tell(usage({"rate_limits": None}), signed_in(plan=None))
        self.fails("no_report")


class ShapeTest(Base):
    def meters(self, *rows):
        self.install().tell(answer(*rows))
        return self.refresh(force=True).meters

    def test_no_meters_is_an_answer(self):
        self.install().tell(answer())
        state = self.refresh()
        self.assertEqual((state.status, state.meters, state.read_at), ("ok", (), NOW))

    def test_bad_rows_are_left_out(self):
        good = row("weekly_all", 7)
        bad = [row(percent=p) for p in (None, True, "5", -1, float("nan"), float("inf"), 10**400)]
        bad += [row(kind=""), {"percent": 3}, "x"]
        self.assertEqual([m.kind for m in self.meters(*bad, good)], ["weekly_all"])

    def test_odd_fields(self):
        only = self.meters({"kind": "a\u202eb\nc" + "d" * 500, "percent": 130, "scope": [],
                            "resets_at": 5, "group": 7, "severity": None, "is_active": "yes"})[0]
        self.assertEqual(only.kind[:5], "a b c")
        self.assertLessEqual(len(only.kind), 60)
        self.assertEqual((only.percent, only.scope, only.resets_at, only.group, only.severity,
                          only.active), (100, None, None, "", "normal", False))

    def test_times(self):
        for text, moment in (("2027-01-14T13:33:00Z", RESET), ("2027-01-14T15:33:00+02:00", RESET),
                             ("2027-01-14T13:33:00", None), ("soon", None)):
            self.assertEqual(self.meters(row(resets_at=text))[0].resets_at, moment, text)

    def test_many_rows(self):
        self.assertEqual(len(self.meters(*[row()] * 500)), limits.MAX_METERS)


class WhenTest(Base):
    def setUp(self):
        super().setUp()
        self.install()

    def read(self, now, **how):
        """Whether Claude Code was asked."""
        before = len(self.claude.calls)
        self.last = self.refresh(now, **how)
        return len(self.claude.calls) > before

    def test_the_interval(self):
        self.assertTrue(self.read(NOW))
        self.assertFalse(self.read(NOW + 299))
        self.assertTrue(self.read(NOW + 300))

    def test_opened_comes_sooner_but_not_at_once(self):
        self.read(NOW)
        self.assertFalse(self.read(NOW + 59, opened=True))
        self.assertTrue(self.read(NOW + 60, opened=True))

    def test_opened_looks_at_once_for_a_new_or_updated_claude(self):
        for before in ("missing", "old"):
            with self.subTest(before):
                self.claude.tell(usage(version="2.1.200"))
                if before == "missing":
                    self.claude.program.unlink()
                self.refresh(NOW, force=True)
                self.assertEqual(self.codes(limits.load(NOW)), ["claude_" + before])
                self.assertFalse(self.read(NOW + 1))
                self.install()
                self.assertTrue(self.read(NOW + 1, opened=True))
                self.assertEqual(self.last.status, "ok")

    def test_force(self):
        self.read(NOW)
        self.assertTrue(self.read(NOW + 1, force=True))

    def test_a_new_interval_counts_at_once(self):
        self.read(NOW, interval=3600)
        self.assertFalse(self.read(NOW + 200, interval=900))
        self.assertEqual(self.last.next_try_at, NOW + 900)
        self.assertFalse(self.read(NOW + 900, interval=7200))
        self.assertEqual(self.last.next_try_at, NOW + 7200)

    def test_back_off_grows_to_an_hour_and_ends(self):
        self.claude.tell(usage({"rate_limits": None}))
        now, waits = NOW, []
        for _ in range(6):
            self.assertTrue(self.read(now))
            waits.append(self.last.next_try_at - now)
            self.assertFalse(self.read(self.last.next_try_at - 1, opened=True))
            now = self.last.next_try_at
        self.assertEqual(waits, [300, 600, 1200, 2400, 3600, 3600])
        self.claude.tell()
        self.assertTrue(self.read(now - 1, force=True))
        self.assertEqual(self.last.next_try_at, now - 1 + 300)
        self.claude.tell(usage({"rate_limits": None}))
        self.read(now + 300)
        self.assertEqual(self.last.next_try_at, now + 600)  # it starts small again

    def test_a_long_interval_does_not_make_back_off_longer(self):
        self.claude.tell(usage({"rate_limits": None}))
        self.read(NOW, interval=7200)
        self.assertEqual(self.last.next_try_at, NOW + 3600)

    def test_signed_out_is_checked_at_every_interval(self):
        self.claude.tell(usage(), SIGNED_OUT)
        for turn in range(5):
            self.assertTrue(self.read(NOW + 300 * turn))

    def test_the_clock_was_set_back(self):
        self.read(NOW)
        self.assertTrue(self.read(NOW - 7200))
        self.assertEqual(self.last.read_at, NOW - 7200)
        self.claude.tell(usage({"rate_limits": None}))
        self.read(NOW)
        self.assertTrue(self.read(NOW - 7200))

    def test_a_saved_wait_that_is_too_long_ends(self):
        self.claude.tell(usage({"rate_limits": None}))
        self.read(NOW)
        saved = store.read_json(limits.FILE)
        saved["state"]["next_try_at"] = NOW + 10**8
        store.write_json(limits.FILE, saved)
        self.assertFalse(self.read(NOW + 3599))
        self.assertTrue(self.read(NOW + 3600))


class SavedFileTest(Base):
    def test_unreadable(self):
        self.install()
        state = {"meters": [], "problems": []}
        for text in ("{", "[]", "3", "{}", "[" * 100_000, "\udcff", json.dumps({"version": 2}),
                     json.dumps({"version": 1, "tried_at": "x", "failures": 0, "plan_at": 1, "state": state}),
                     json.dumps({"version": 1, "tried_at": 1, "failures": 0, "plan_at": 1,
                                 "state": state | {"new": 1}}),
                     json.dumps({"version": 1, "tried_at": 1, "failures": 0, "plan_at": 1, "state":
                                 state | {"meters": [{"kind": 5, "percent": 1, "resets_at": 1}]}}),
                     json.dumps({"version": 1, "tried_at": 1, "failures": 0, "plan_at": 1, "state":
                                 state | {"meters": [{"kind": "x", "percent": float("nan"),
                                                      "resets_at": 1}]}})):
            with self.subTest(text[:90]):
                store.data_dir().mkdir(parents=True, exist_ok=True)
                (store.data_dir() / limits.FILE).write_bytes(text.encode(errors="surrogateescape"))
                with self.assertRaises(BurnglassError) as caught:
                    limits.load(NOW)
                self.assertEqual(caught.exception.problem.code, "limits_unreadable")
                self.assertEqual(self.refresh().status, "ok")  # a new reading repairs it

    def test_no_place_to_save(self):
        self.install()
        with mock.patch.object(store, "write_json", side_effect=OSError):
            state = limits.refresh(NOW, 300, False, False)
        self.assertEqual((state.status, len(state.meters), self.codes(state)),
                         ("ok", 1, ["limits_unreadable"]))
        with mock.patch.object(store, "locked", side_effect=OSError), \
                self.assertRaises(BurnglassError):
            limits.refresh(NOW, 300, False, False)


class HangingTest(Base):
    def setUp(self):
        super().setUp()
        # The fake `claude` inherits how this process treats signals.
        for number in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        normal_signals()
        self.install()
        patch = mock.patch.multiple(limits, USAGE_SECONDS=1, STATUS_SECONDS=1)
        patch.start()
        self.addCleanup(patch.stop)

    def child_is_gone(self):
        pid = int(self.claude.child.read_text())
        for _ in range(50):
            if not alive(pid):
                return True
            time.sleep(0.05)
        os.kill(pid, signal.SIGKILL)
        return False

    def test_a_hanging_command_is_ended_with_its_children(self):
        for story, codes in (({"usage": {"sleep": 60, "child": True}}, ["claude_timeout"]),
                             ({"auth": {"sleep": 60, "child": True}}, [])):  # limits are there
            with self.subTest(story):
                self.claude.tell(**story)
                started = time.monotonic()
                state = self.refresh(force=True)
                self.assertLess(time.monotonic() - started, 5)
                self.assertEqual(self.codes(state), codes)
                self.assertFalse(alive(self.claude.calls[-1]["pid"]))
                self.assertTrue(self.child_is_gone())

    def test_one_that_ignores_the_stop_signal(self):
        self.claude.tell({"sleep": 60, "ignores_stop": True})
        with mock.patch.object(limits, "GRACE_SECONDS", 0.5):
            started = time.monotonic()
            self.assertEqual(self.codes(self.refresh()), ["claude_timeout"])
        self.assertLess(time.monotonic() - started, 5)
        self.assertFalse(alive(self.claude.calls[-1]["pid"]))

    def test_a_child_that_stays_does_not_delay_a_good_answer(self):
        self.claude.tell(answer(row()) | {"child": True})
        started = time.monotonic()
        with mock.patch.object(limits, "USAGE_SECONDS", 30):
            self.assertEqual(self.refresh().status, "ok")
        self.assertLess(time.monotonic() - started, 5)
        os.kill(int(self.claude.child.read_text()), signal.SIGKILL)  # Burnglass leaves it alone

    def test_too_much_output_is_forgotten_but_not_stopped(self):
        self.claude.tell(answer(row()) | {"blocks": 100})  # 6.5 MB
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with mock.patch.multiple(limits, USAGE_SECONDS=30, MAX_OUTPUT=300_000):
            self.assertEqual(self.codes(self.refresh()), ["claude_failed"])
        self.assertLess(tracemalloc.get_traced_memory()[1], 3_000_000)
        self.assertEqual(self.claude.finished.read_text(), "x")

    def test_a_large_answer_is_whole(self):
        self.claude.tell(answer(*[row()] * 5000, row()))
        with mock.patch.object(limits, "USAGE_SECONDS", 30):
            self.assertEqual(self.refresh().status, "ok")


class SignInTest(Base):
    """A `claude` that ends too soon can sign the user out. docs/plan.md has the experiments."""

    def setUp(self):
        super().setUp()
        self.install()

    def asked(self, now, **how):
        before = len(self.claude.calls)
        self.last = self.refresh(now, **how)
        return self.claude.order[before:]

    def test_the_limits_first_and_the_status_rarely(self):
        self.assertEqual(self.asked(NOW), ["usage", "status"])
        self.assertEqual(self.asked(NOW + 300), ["usage"])
        self.assertEqual(self.last.plan, "max")
        self.assertEqual(self.asked(NOW + 600, force=True), ["usage", "status"])
        self.assertEqual(self.asked(NOW + 86_000), ["usage"])
        self.assertEqual(self.asked(NOW + 87_000), ["usage", "status"])

    def test_no_answer_about_the_plan_is_asked_again(self):
        """Once as the first question, and once with another plan name known from before."""
        for known in (False, True):
            with self.subTest(known=known):
                start = NOW + 100_000 * known
                if known:
                    self.claude.tell(auth=signed_in("pro"))
                    self.refresh(start - 300, force=True)
                self.claude.tell(auth={"text": "nonsense"})
                self.assertEqual(self.asked(start, force=True), ["usage", "status"])
                self.claude.tell(auth=signed_in("max"))
                self.assertEqual(self.asked(start + 300), ["usage", "status"])
                self.assertEqual(self.last.plan, "max")
                self.assertEqual(self.asked(start + 600), ["usage"])

    def test_no_status_after_a_failure(self):
        for story in (usage({"rate_limits": None}), {"text": "", "code": 1}, {"sleep": 60}):
            with self.subTest(story), mock.patch.object(limits, "USAGE_SECONDS", 1):
                self.claude.tell(story)
                self.assertNotIn("status", self.asked(NOW, force=True))

    def test_the_status_reaches_no_server(self):
        os.environ.update(https_proxy="http://proxy.example.com", NO_PROXY="*")
        self.refresh()
        call = self.claude.calls[1]
        settings = json.loads(call["args"][call["args"].index("--settings") + 1])["env"]
        for place in (call["env"], settings):
            for name in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
                self.assertEqual(place[name], "http://127.0.0.1:9")
            self.assertEqual((place["NO_PROXY"], place["no_proxy"]), ("", ""))

    def test_a_failed_status_does_not_spoil_a_reading(self):
        self.refresh()
        self.claude.tell(auth={"sleep": 60})
        with mock.patch.object(limits, "STATUS_SECONDS", 1):
            state = self.refresh(NOW + 1, force=True)
        self.assertEqual((state.status, state.plan, state.read_at), ("ok", "max", NOW + 1))

    def test_a_new_plan_name_after_a_new_sign_in(self):
        self.refresh()
        self.claude.tell(usage(), SIGNED_OUT)
        self.refresh(NOW + 300)
        self.claude.tell(auth=signed_in("pro"))
        self.assertEqual(self.refresh(NOW + 600).plan, "pro")

    def test_time_for_a_slow_renewal(self):
        """Claude Code itself gives up after 37 seconds at most."""
        self.assertGreaterEqual(limits.USAGE_SECONDS, 120)

    def test_a_restart_of_the_shell_leaves_claude_alone(self):
        """systemd ends what is in the shell's own group, so `claude` must start through scope."""
        with mock.patch.object(scope, "start", wraps=scope.start) as start:
            self.refresh()
        self.assertEqual([call.args[0][1:] for call in start.call_args_list],
                         [call["args"] for call in self.claude.calls])
        for call in start.call_args_list:  # others can read the description
            self.assertNotIn(str(self.home), call.args[1])

    def test_stopping_burnglass_leaves_claude_alone(self):
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGKILL):
            with self.subTest(number):
                self.claude.finished.unlink(missing_ok=True)
                self.claude.tell({"sleep": 1.5})
                before = len(self.claude.calls)
                script = subprocess.Popen(
                    [sys.executable, backend.CODE / "main.py", "limits", "--force"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                for _ in range(200):
                    if len(self.claude.calls) > before:
                        break
                    time.sleep(0.05)
                script.send_signal(number)
                script.wait(10)
                for _ in range(100):
                    if self.claude.finished.exists():
                        break
                    time.sleep(0.05)
                self.assertTrue(self.claude.finished.exists())


class TwoWidgetsTest(Base):
    def test_only_the_first_asks(self):
        self.install().tell(answer(row()) | {"sleep": 0.5})
        results = []
        def one():
            results.append(limits.refresh(int(time.time()), 300, True, False))
        widgets = [threading.Thread(target=one) for _ in range(3)]
        for widget in widgets:
            widget.start()
        for widget in widgets:
            widget.join()
        self.assertEqual(self.claude.readings, 1)
        self.assertEqual([r.status for r in results], ["ok"] * 3)

    def test_the_wait_for_the_lock_counts(self):
        """The second one waited two minutes, so its own idea of the time is old."""
        self.install()
        self.refresh(NOW + 119)
        clock = iter([0.0, 120.0])
        real = time.monotonic
        with mock.patch.object(limits.time, "monotonic", side_effect=lambda: next(clock, real())):
            state = self.refresh(NOW)
        self.assertEqual((state.status, state.read_at), ("ok", NOW + 119))
        self.assertEqual(len(self.claude.calls), 2)  # both from the first reading


class WholeCommandTest(Base):
    def test_the_script(self):
        self.install()
        done = subprocess.run([sys.executable, backend.CODE / "main.py", "limits"],
                              capture_output=True, text=True, cwd="/")
        doc = json.loads(done.stdout)
        self.assertEqual((done.returncode, done.stderr, doc["limits"]["status"]), (0, "", "ok"))
        self.assertEqual(doc["limits"]["meters"][0]["label"], "5-hour limit")
        self.assertEqual(doc["claude"], {"installed": True, "signed_in": True, "plan": "max"})
