import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.support import backend
from tests.support.fake_claude import FakeClaude
from burnglass import cli, limits, scope, signin, store
from burnglass.contract import LimitState

# A terminal: notes its words, then runs what stands after the separator. `{how}` is its story.
TERMINAL = """#!{python}
import json, os, signal, subprocess, sys, time
with open({notes!r}, "a") as out:
    out.write(json.dumps({{"words": sys.argv, "cwd": os.getcwd()}}) + "\\n")
command = sys.argv[sys.argv.index({before!r}) + 1:] if {before!r} else sys.argv[1:]
def run():
    environment = os.environ | {{"CLAUDE_CONFIG_DIR": "/another/folder"}}
    return subprocess.Popen(command, env=environment, stdin=subprocess.DEVNULL)
{how}
"""
NORMAL = "sys.exit(run().wait() and 0)"


class SignInTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name).resolve()
        self.home, self.bin = root / "home", root / "bin"
        self.notes, self.runtime = root / "notes", root / "runtime"
        for each in (self.home, self.bin, self.notes, self.runtime):
            each.mkdir()
        clean = {"HOME": str(self.home), "PATH": str(self.bin), "XDG_RUNTIME_DIR": str(self.runtime),
                 "XDG_DATA_DIRS": str(root / "share")}
        for patch in (mock.patch.dict(os.environ, clean, clear=True),
                      mock.patch.object(limits, "SYSTEM_FOLDERS", ()),
                      mock.patch.object(scope, "SYSTEMD", root / "no-systemd")):
            patch.start()
            self.addCleanup(patch.stop)
        self.claude = FakeClaude(self.home / ".local/bin", self.notes)
        # The window outlives the command on purpose, and Python warns about that.
        quiet = warnings.catch_warnings(action="ignore", category=ResourceWarning)
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def terminal(self, name="konsole", how=NORMAL, before="-e"):
        self.program(name, TERMINAL.format(
            python=sys.executable, notes=str(self.notes / "terminals"), before=before, how=how))

    def program(self, name, text):
        (self.bin / name).write_text(text)
        (self.bin / name).chmod(0o755)

    def chosen(self, **settings):
        """What kreadconfig6 would find in the user's settings."""
        self.program("kreadconfig6", f"""#!{sys.executable}
import sys
assert sys.argv[1:6] == ["--file", "kdeglobals", "--group", "General", "--key"]
print({settings!r}.get(sys.argv[6], ""))
""")

    @property
    def opened(self):
        file = self.notes / "terminals"
        lines = file.read_text().splitlines() if file.exists() else []
        return [json.loads(line) for line in lines]

    @property
    def names(self):
        return [os.path.basename(each["words"][0]) for each in self.opened]

    def sign_in(self):
        return signin.open_window()["result"]

    # --- The login

    def test_it_runs_the_plain_login(self):
        self.terminal()
        os.environ["CLAUDE_CONFIG_DIR"] = "/made/up"
        self.assertEqual(signin.open_window(),
                         {"result": "done", "command": "~/.local/bin/claude auth login"})
        call, = self.claude.calls
        self.assertEqual(call["args"], ["auth", "login"])
        # The folder that the readings use, not the one of a terminal that was open before
        self.assertEqual(call["env"]["CLAUDE_CONFIG_DIR"], "/made/up")
        self.assertEqual(call["env"]["PATH"].split(":")[0], str(self.claude.program.parent))
        self.assertEqual(self.opened[0]["cwd"], str(self.home))
        self.assertEqual(list(self.runtime.iterdir()), [])

    def test_no_folder_set_means_no_folder(self):
        self.terminal()
        self.sign_in()
        self.assertNotIn("CLAUDE_CONFIG_DIR", self.claude.calls[0]["env"])

    def test_a_login_that_fails(self):
        self.terminal()
        self.claude.tell(auth={"code": 1})
        self.assertEqual(self.sign_in(), "failed")

    def test_without_claude(self):
        self.terminal()
        self.claude.program.unlink()
        self.assertEqual(signin.open_window(), {"result": "no_claude", "command": None})
        self.assertEqual(self.opened, [])

    def test_a_terminal_that_ends_at_once_but_has_a_window(self):
        self.terminal(how="run()")
        self.claude.tell(auth={"sleep": 1})
        self.assertEqual(self.sign_in(), "done")
        self.assertTrue(self.claude.finished.exists())

    def test_a_closed_window_waits_for_the_login_to_end(self):
        """Else the next `claude` starts while this one may still save."""
        for number in (signal.SIGHUP, signal.SIGINT):
            with self.subTest(number):
                self.claude.finished.unlink(missing_ok=True)
                self.terminal(how=f"p = run(); time.sleep(1); p.send_signal({int(number)}); p.wait()")
                self.claude.tell(auth={"sleep": 2})
                self.assertEqual(self.sign_in(), "done")
                self.assertTrue(self.claude.finished.exists())

    def test_the_login_gets_normal_signals(self):
        """Ctrl+C must end it, so it must not inherit that we ignore it."""
        self.terminal(how="p = run(); time.sleep(1); pid = json.loads(open("
                      f"{str(self.notes / 'calls')!r}).readline())['pid']; os.kill(pid, 2); p.wait()")
        self.claude.tell(auth={"sleep": 20})
        start = time.monotonic()
        self.assertEqual(self.sign_in(), "failed")
        self.assertLess(time.monotonic() - start, 10)

    def test_a_window_that_is_killed(self):
        self.terminal(how="p = run(); time.sleep(1); p.kill(); p.wait()")
        self.claude.tell(auth={"sleep": 2})
        self.assertEqual(self.sign_in(), "failed")

    def test_waiting_ends_and_leaves_the_login_alone(self):
        self.terminal(how="run()")
        self.claude.tell(auth={"sleep": 2})
        with mock.patch.object(signin, "WAIT_SECONDS", 1):
            self.assertEqual(self.sign_in(), "waiting")
        self.assertFalse(self.claude.finished.exists())
        deadline = time.monotonic() + 10
        while not self.claude.finished.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertTrue(self.claude.finished.exists())

    def test_no_reading_starts_while_any_login_runs(self):
        """Also from another widget, or after Plasma's shell restarted: only the window is left."""
        self.terminal(how="run()")
        self.claude.tell(auth={"sleep": 2})
        with mock.patch.object(signin, "WAIT_SECONDS", 1):
            self.assertEqual(self.sign_in(), "waiting")
        self.assertEqual(limits.refresh(int(time.time()), 300, False, True), LimitState())
        self.assertEqual(self.claude.readings, 0)
        deadline = time.monotonic() + 10
        while store.is_signing_in() and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(limits.refresh(int(time.time()), 300, False, True).status, "ok")
        self.assertTrue(self.claude.finished.exists())

    def test_a_reading_can_start_as_soon_as_the_end_is_known(self):
        self.terminal()
        self.assertEqual(self.sign_in(), "done")
        self.assertFalse(store.is_signing_in())

    def test_the_window_promises_no_reading_when_nobody_waits(self):
        folder = self.notes / "window"
        folder.mkdir()
        (folder / "login.json").write_text(json.dumps(
            {"program": str(self.claude.program), "config_dir": None}))
        os.mkfifo(folder / "news")
        for waits, words in ((True, "limits now."), (False, "at its next reading.")):
            with self.subTest(waits):
                news = os.open(folder / "news", os.O_RDONLY | os.O_NONBLOCK)
                self.claude.tell(auth={"sleep": 1})
                window = subprocess.Popen(
                    [sys.executable, str(signin.WINDOW_SCRIPT), str(folder)],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, text=True)
                window.stdout.readline()
                if not waits:
                    os.close(news)
                self.assertIn(words, window.communicate(timeout=20)[0])
                if waits:
                    os.close(news)

    # --- Which terminal

    def test_the_users_own_choice_comes_first(self):
        self.terminal()
        self.terminal("mine")
        self.chosen(TerminalApplication="mine --title 'two words'")
        self.assertEqual(self.sign_in(), "done")
        self.assertEqual(self.names, ["mine"])
        self.assertEqual(self.opened[0]["words"][1:4], ["--title", "two words", "-e"])

    def test_a_choice_by_its_desktop_file(self):
        self.terminal()
        self.terminal("mine")
        folder = Path(os.environ["XDG_DATA_DIRS"]) / "applications"
        folder.mkdir(parents=True)
        (folder / "org.mine.desktop").write_text(
            "[Desktop Entry]\nExec=mine --new %U\nExec[de]=x\n[Desktop Action a]\nExec=other\n")
        self.chosen(TerminalService="org.mine.desktop", TerminalApplication="gone")
        self.assertEqual(self.sign_in(), "done")
        self.assertEqual(self.names, ["mine"])
        self.assertEqual(self.opened[0]["words"][1:3], ["--new", "-e"])

    def test_terminals_with_another_way_to_name_the_command(self):
        for name, before in (("xdg-terminal-exec", ""), ("gnome-terminal", "--"),
                             ("ptyxis", "--"), ("kgx", "--"),
                             ("xfce4-terminal", "-x")):
            with self.subTest(name):
                self.terminal(name, before=before)
                self.assertEqual(self.sign_in(), "done")
                self.assertEqual(self.names[-1], name)
                (self.bin / name).unlink()

    def test_one_that_does_not_start_makes_room_for_the_next(self):
        self.terminal(how="sys.exit(1)")
        self.terminal("xterm")
        self.assertEqual(self.sign_in(), "done")
        self.assertEqual(self.names, ["konsole", "xterm"])

    def test_none(self):
        self.assertEqual(signin.open_window(),
                         {"result": "no_terminal", "command": "~/.local/bin/claude auth login"})

    def test_a_slow_one_does_not_get_a_second_window(self):
        self.terminal(how="time.sleep(3)")
        self.terminal("xterm")
        with mock.patch.object(signin, "START_SECONDS", 1):
            self.assertEqual(self.sign_in(), "no_terminal")
        time.sleep(0.5)  # a second one would need a moment to note that it runs
        self.assertEqual(self.names, ["konsole"])

    def test_a_scope_of_its_own(self):
        self.terminal()
        scoped = self.notes / "scoped"
        for works in (True, False):
            with self.subTest(works), mock.patch.object(scope, "SYSTEMD", self.home):
                self.program("systemd-run", f"""#!{sys.executable}
import os, sys
open({str(scoped)!r}, "a").write(" ".join(sys.argv[1:sys.argv.index("--")]) + "\\n")
words = sys.argv[sys.argv.index("--") + 1:]
os.execvp(words[0], words) if {works} else sys.exit(1)
""")
                self.assertEqual(self.sign_in(), "done")
        calls = scoped.read_text().splitlines()
        self.assertEqual(len(calls), 2)
        self.assertIn("--description=Burnglass", calls[0])
        self.assertEqual(len(self.claude.calls), 2)

    # --- The command to type

    def test_the_command_is_safe_to_paste(self):
        odd = self.home / "a b;$(x)" / "claude"
        self.assertEqual(signin._to_type(str(odd)), "~/'a b;$(x)/claude' auth login")
        self.assertEqual(signin._to_type("/opt/it's/claude"), "'/opt/it'\"'\"'s/claude' auth login")

    def test_a_folder_with_odd_characters(self):
        odd = self.home / "a b;$(touch x)'"
        shutil.copytree(backend.CODE, odd, ignore=shutil.ignore_patterns("__pycache__"))
        self.terminal()
        with mock.patch.object(signin, "WINDOW_SCRIPT", odd / "sign_in_window.py"):
            self.assertEqual(self.sign_in(), "done")

    # --- The command line

    def run_command(self, *options):
        return cli.run(cli._parser().parse_args(["sign-in", *options]))

    def test_the_document(self):
        self.terminal()
        document = self.run_command()
        self.assertEqual(document["sign_in"]["result"], "done")
        self.assertEqual(document["command_problems"], [])
        self.assertEqual(self.claude.order, ["status"])  # "auth login", and nothing else

    def test_sample_data_opens_nothing(self):
        self.terminal()
        self.assertIsNone(self.run_command("--sample", "signed-out")["sign_in"])
        self.assertEqual(self.opened, [])


if __name__ == "__main__":
    unittest.main()
