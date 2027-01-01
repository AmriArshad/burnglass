"""install.sh, with stand-ins for Plasma's programs. container/install-test.sh uses the real ones."""

import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from tests.support.signals import normal_signals

REPO = Path(__file__).resolve().parent.parent
ID = "com.github.amriarshad.burnglass"


class Install(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        # A space and a quote, because a user's folder can have both.
        self.root = Path(holder.name) / "it's a test"
        self.source, self.home, self.bin = (self.root / n for n in ("source", "home", "bin"))
        for folder in (self.source, self.home, self.bin):
            folder.mkdir(parents=True)
        shutil.copytree(REPO / "package", self.source / "package",
                        ignore=shutil.ignore_patterns("__pycache__"))
        script = (REPO / "install.sh").read_text()
        line = "system_path=/usr/local/bin:/usr/bin:/bin\n"
        self.assertEqual(script.count(line), 1)
        # The real programs of this computer must not take the place of the stand-ins.
        (self.source / "install.sh").write_text(script.replace(line, "system_path=$STAND_INS\n"))
        self.stand_in("id", "echo 1000")
        self.stand_in("plasmashell", "echo plasmashell 6.3.2")
        self.stand_in("kpackagetool6", "exit 0")
        self.stand_in("python3", f'exec "{sys.executable}" "$@"')
        self.data = self.home / ".local/share"

    def stand_in(self, name, code):
        path = self.bin / name
        path.write_text(f"#!/bin/bash\n{code}\n")
        path.chmod(0o755)

    def command(self, *options):
        return ["bash", str(self.source / "install.sh"), *options]

    def environment(self, **more):
        return {"HOME": str(self.home), "PATH": f"{self.bin}:/usr/bin:/bin",
                "STAND_INS": str(self.bin), "PYTHONDONTWRITEBYTECODE": "1"} | more

    def run_it(self, *options, code=0, **environment):
        result = subprocess.run(self.command(*options), env=self.environment(**environment),
                                cwd="/", capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout + result.stderr

    @property
    def widget(self):
        return self.data / "plasma/plasmoids" / ID

    @property
    def icon(self):
        return self.data / f"icons/hicolor/scalable/apps/{ID}.svg"

    def files(self, folder):
        return {str(p.relative_to(folder)): p.read_bytes()
                for p in folder.rglob("*") if p.is_file()}

    def change_source(self, text="// new\n"):
        with open(self.source / "package/contents/ui/main.qml", "a") as out:
            out.write(text)

    def assert_installed(self):
        self.assertEqual(self.files(self.widget), self.files(self.source / "package"))
        self.assertEqual(self.icon.read_bytes(),
                         (self.source / "package/contents/icons/burnglass.svg").read_bytes())
        self.assert_tidy()

    def assert_tidy(self):
        left = [p.name for p in self.widget.parent.iterdir() if p.name != ID]
        self.assertEqual(left, [])

    def test_first_installation(self):
        said = self.run_it()
        self.assertIn("is installed", said)
        self.assertIn("Add or Manage Widgets", said)
        self.assertLess(said.index("Exit Edit Mode"), said.index("Click Burnglass"))
        self.assert_installed()
        # Nothing else in the home folder: above all nothing of Claude Code's.
        self.assertEqual([p.name for p in self.home.iterdir()], [".local"])
        self.assertEqual({p.name for p in self.data.iterdir()}, {"plasma", "icons"})

    def test_the_icon_has_the_name_in_the_metadata(self):
        self.run_it()
        self.assertIn(f'"Icon": "{self.icon.stem}"', (self.widget / "metadata.json").read_text())

    def test_same_version_again(self):
        self.run_it()
        # Python leaves this while the widget runs. It is not a change.
        (self.widget / "contents/code/burnglass/__pycache__").mkdir()
        (self.widget / "contents/code/burnglass/__pycache__/x.pyc").write_text("x")
        said = self.run_it()
        self.assertIn("already installed", said)
        self.assertNotIn("Log out", said)

    def test_a_lost_icon_comes_back(self):
        self.run_it()
        self.icon.unlink()
        self.run_it()
        self.assert_installed()

    def test_update_replaces_everything(self):
        self.run_it()
        (self.widget / "contents/ui/Old.qml").write_text("// no longer in the new version")
        self.change_source()
        (self.source / "package/contents/code/__pycache__").mkdir()
        (self.source / "package/contents/code/__pycache__/x.pyc").write_text("x")
        said = self.run_it()
        shutil.rmtree(self.source / "package/contents/code/__pycache__")
        self.assertIn("is updated", said)
        self.assertIn("Log out and in", said)
        self.assert_installed()

    def test_a_linked_widget_folder_is_replaced_and_its_target_stays(self):
        work = self.root / "work"
        work.mkdir()
        (work / "mine").write_text("x")
        self.widget.parent.mkdir(parents=True)
        for option in ([], ["--uninstall"]):
            with self.subTest(option=option):
                shutil.rmtree(self.widget, ignore_errors=True)
                self.widget.symlink_to(work)
                self.run_it(*option)
                self.assertFalse(self.widget.is_symlink())
                self.assertTrue((work / "mine").exists())

    def test_what_is_missing(self):
        old = 'case "$2" in *version_info*) exit 1;; esac'
        no_sqlite = 'case "$2" in *sqlite3*) exit 1;; esac'
        for name, code, words in (
            ("plasmashell", "echo plasmashell 5.27.11", "This is Plasma 5.27.11"),
            ("plasmashell", None, "plasmashell was not found"),
            ("kpackagetool6", None, "kpackagetool6 was not found"),
            ("python3", old, "is too old"),
            ("python3", no_sqlite, "has no SQLite"),
        ):
            with self.subTest(words=words):
                before = (self.bin / name).read_text()
                if code is None:
                    (self.bin / name).unlink()
                    # Whatever this computer has of Plasma must not be found either.
                    path = self.only_basics()
                else:
                    self.stand_in(name, code)
                    path = f"{self.bin}:/usr/bin:/bin"
                said = self.run_it(code=1, PATH=path)
                self.assertIn(words, said)
                self.assertEqual(said.count("install: "), 2, said)  # this, and "Nothing was changed."
                self.assertFalse(self.data.exists())
                self.stand_in(name, before.split("\n", 1)[1])

    def test_checks_the_python_that_plasma_finds(self):
        # A shell often knows another python3 first, for example from pyenv. Plasma does not.
        shells = self.root / "shells"
        shells.mkdir()
        shutil.copy(self.bin / "python3", shells)
        (shells / "python3").write_text("#!/bin/bash\nexit 1\n")
        path = f"{shells}:{self.bin}:/usr/bin:/bin"
        self.run_it(PATH=path)
        (self.bin / "python3").replace(shells / "python3")
        self.stand_in("python3", "exit 1")
        self.assertIn(f"{self.bin}/python3 is too old", self.run_it(code=1, PATH=path))

    def only_basics(self):
        """A PATH with the stand-ins and what install.sh itself uses."""
        basics = self.root / "basics"
        if not basics.exists():
            basics.mkdir()
            for tool in ("bash", "cat", "cp", "dirname", "find", "grep", "head", "mkdir", "mktemp",
                         "chmod", "flock", "mv", "readlink", "rm", "sed", "sha256sum", "sort", "timeout", "xargs"):
                (basics / tool).symlink_to(shutil.which(tool, path="/usr/bin:/bin"))
        return f"{self.bin}:{basics}"

    def test_uses_only_basic_programs(self):
        self.run_it(PATH=self.only_basics())
        self.assert_installed()
        self.assertIn("already installed", self.run_it(PATH=self.only_basics()))
        self.run_it("--uninstall", PATH=self.only_basics())

    def test_unknown_plasma_version_is_no_obstacle(self):
        self.stand_in("plasmashell", "exit 139")
        self.assertIn("version of Plasma is not known", self.run_it())
        self.assert_installed()

    def test_a_failure_brings_the_old_version_back(self):
        self.run_it()
        good = self.files(self.widget)
        main = self.source / "package/contents/code/main.py"
        script = main.read_text()
        for what in ("the new version does not run", "Plasma refuses it", "the icon cannot be saved"):
            with self.subTest(what):
                self.change_source()
                if what.startswith("the new"):
                    main.write_text("raise SystemExit(1)")
                elif what.startswith("Plasma"):
                    self.stand_in("kpackagetool6", "exit 1")
                else:
                    self.icon.unlink()
                    self.icon.mkdir()
                said = self.run_it(code=1)
                self.assertIn("as it was before", said)
                self.assertEqual(self.files(self.widget), good)
                self.assert_tidy()
                main.write_text(script)
                self.stand_in("kpackagetool6", "exit 0")

    def test_a_failed_first_installation_leaves_nothing(self):
        self.stand_in("kpackagetool6", "exit 1")
        self.run_it(code=1)
        self.assertFalse(self.widget.exists())
        self.assert_tidy()

    def test_stopped_halfway(self):
        self.run_it()
        good = self.files(self.widget)
        self.change_source()
        # The new version is in its place at this moment, and the old one is not.
        self.stand_in("kpackagetool6", f'touch "{self.root}/now"; sleep 1')
        for stop in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            with self.subTest(stop=stop):
                process = subprocess.Popen(
                    self.command(), env=self.environment(), stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, preexec_fn=normal_signals)
                deadline = time.monotonic() + 20
                while not (self.root / "now").exists() and time.monotonic() < deadline:
                    time.sleep(0.01)
                process.send_signal(stop)
                self.assertNotEqual(process.wait(20), 0)
                self.assertEqual(self.files(self.widget), good)
                self.assert_tidy()
                (self.root / "now").unlink()

    def test_the_icon_goes_back_too(self):
        self.run_it()
        icon = self.icon.read_bytes()
        self.change_source()
        with open(self.source / "package/contents/icons/burnglass.svg", "a") as out:
            out.write("<!-- new -->")
        # Fails right after the new icon is in its place
        script = self.source / "install.sh"
        text = script.read_text()
        place = '    mv -T "$work/icon" "$icon"\n'
        self.assertEqual(text.count(place), 1)
        script.write_text(text.replace(place, place + "    false\n"))
        self.run_it(code=1)
        self.assertEqual(self.icon.read_bytes(), icon)
        self.run_it("--uninstall")
        self.run_it(code=1)
        self.assertFalse(self.icon.exists())

    def test_a_full_disk_does_not_cost_the_icon(self):
        self.run_it()
        icon = self.icon.read_bytes()
        self.change_source()
        # Copying the old icon stops halfway. `mv` copies too when the folders are on two disks.
        for name in ("cp", "mv"):
            self.stand_in(name, f'''to="${{!#}}" from="${{@: -2:1}}"
if [ "$from" = "{self.icon}" ]; then : >"$to"; echo "no space left" >&2; exit 1; fi
exec /usr/bin/{name} "$@"''')
        self.assertIn("as it was before", self.run_it(code=1))
        self.assertEqual(self.icon.read_bytes(), icon)
        self.assertTrue((self.widget / "metadata.json").exists())
        self.assert_tidy()

    def test_uninstall_works_on_a_full_disk(self):
        self.run_it()
        for name in ("cp", "mkdir", "mktemp"):
            self.stand_in(name, f'[ "$*" = "-p {self.data}" ] && exit; echo "no space left" >&2; exit 1')
        said = self.run_it("--uninstall")
        self.assertIn("is removed", said)
        self.assertNotIn("no space left", said)
        self.assertFalse(self.widget.exists())
        self.assertFalse(self.icon.exists())
        self.assert_tidy()

    def test_uninstall_that_fails_changes_nothing(self):
        self.run_it()
        before = self.files(self.data)
        on_icon = f'if [ "${{!#}}" = "{self.icon}" ]; then'
        for name, code, status in (
            ("mv", "echo no >&2; exit 1", 1),
            ("rm", f'{on_icon} echo no >&2; exit 1; fi; exec /usr/bin/rm "$@"', 1),
            # Stopped between the two steps
            ("mv", f'/usr/bin/mv "$@"; [ -e "{self.widget}" ] || kill -TERM $PPID', 143),
        ):
            with self.subTest(name=name, code=code):
                self.stand_in(name, code)
                self.assertIn("as it was before", self.run_it("--uninstall", code=status))
                self.assertEqual(self.files(self.data), before)
                self.assert_tidy()
                (self.bin / name).unlink()

    def test_uninstall_goes_to_the_end_once_the_icon_is_gone(self):
        for what in ("stopped", "nowhere to print"):
            with self.subTest(what):
                self.run_it()
                if what == "stopped":
                    self.stand_in("rm", f'/usr/bin/rm "$@"; [ "${{!#}}" != "{self.icon}" ] || kill -TERM $PPID')
                    self.assertIn("is removed", self.run_it("--uninstall"))
                    (self.bin / "rm").unlink()
                else:
                    with open("/dev/full", "w") as full:
                        done = subprocess.run(self.command("--uninstall"), env=self.environment(),
                                              stdout=full, stderr=subprocess.PIPE, text=True)
                    self.assertNotIn("as it was before", done.stderr)
                self.assertFalse(self.widget.exists())
                self.assertFalse(self.icon.exists())
                self.assert_tidy()

    def test_after_a_power_cut_while_removing_a_link(self):
        theirs = self.root / "work"
        (theirs / "old").mkdir(parents=True)
        self.widget.parent.mkdir(parents=True)
        (self.widget.parent / ".burnglass-install.removed").symlink_to(theirs)
        self.run_it("--uninstall")
        self.assertTrue((theirs / "old").exists())
        self.assert_tidy()

    def test_runs_at_the_same_time(self):
        self.stand_in("kpackagetool6", "sleep 0.1")
        for first in ("nothing installed", "installed"):
            for n in range(3):
                with self.subTest(first=first, n=n):
                    if first == "installed":
                        self.change_source()
                    else:
                        self.run_it("--uninstall")
                    runs = [subprocess.Popen(self.command(), env=self.environment(), stderr=subprocess.STDOUT,
                                             stdout=subprocess.PIPE, text=True) for _ in range(3)]
                    said = [run.communicate(timeout=30)[0] for run in runs]
                    self.assertEqual([run.returncode for run in runs], [0, 0, 0], said)
                    self.assertEqual(sum("already installed" in words for words in said), 2, said)
                    self.assert_installed()

    def test_a_read_only_source(self):
        # As root, permissions do not count, so look at what the copy allows.
        folders = [p for p in [self.source / "package", *(self.source / "package").rglob("*")] if p.is_dir()]
        for folder in folders:
            folder.chmod(0o555)
        self.addCleanup(lambda: [folder.chmod(0o755) for folder in folders])
        self.run_it()
        for folder in [self.widget, *self.widget.rglob("*")]:
            self.assertTrue(folder.stat().st_mode & 0o200, folder)
        self.run_it("--uninstall")
        self.assert_tidy()

    def test_started_from_elsewhere(self):
        link = self.root / "link.sh"
        link.symlink_to(self.source / "install.sh")
        other = self.root / "other/source"
        other.mkdir(parents=True)
        for words, folder in (([link], "/"), (["source/install.sh"], self.root)):
            with self.subTest(words=words):
                done = subprocess.run(["bash", *words], cwd=folder, capture_output=True, text=True,
                                      env=self.environment(CDPATH=str(other.parent)))
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                self.assert_installed()

    def test_after_a_power_cut(self):
        self.run_it()
        good = self.files(self.widget)
        cut = self.widget.parent / ".burnglass-install.abcdef"
        cut.mkdir()
        self.widget.rename(cut / "old")
        self.stand_in("kpackagetool6", "exit 1")
        self.change_source()
        self.run_it(code=1)
        self.assertEqual(self.files(self.widget), good)
        self.assert_tidy()

    def test_uninstall_keeps_the_history(self):
        self.run_it()
        history = self.data / "burnglass/history.sqlite3"
        history.parent.mkdir()
        history.write_text("numbers")
        said = self.run_it("--uninstall")
        self.assertIn("is removed", said)
        self.assertFalse(self.widget.exists())
        self.assertFalse(self.icon.exists())
        self.assert_tidy()
        self.assertEqual(history.read_text(), "numbers")
        self.assertIn(str(history.parent), said)
        # The printed command must work as it stands, also with odd folder names.
        command = said.split("To delete it too: ")[1].strip()
        subprocess.run(["bash", "-c", command], check=True, stdin=subprocess.DEVNULL)
        self.assertFalse(history.parent.exists())
        self.assertIn("is not installed", self.run_it("--uninstall"))

    def test_uninstall_works_without_plasma(self):
        self.run_it()
        for name in ("plasmashell", "kpackagetool6", "python3"):
            (self.bin / name).unlink()
        self.run_it("--uninstall", PATH=self.only_basics())
        self.assertFalse(self.widget.exists())

    def test_another_data_folder(self):
        self.data = self.root / "data"
        self.run_it(XDG_DATA_HOME=str(self.data))
        self.assert_installed()
        self.assertEqual(list(self.home.iterdir()), [])
        self.data = self.home / ".local/share"
        self.run_it(XDG_DATA_HOME="relative")
        self.assert_installed()

    def test_refuses(self):
        self.stand_in("id", "echo 0")
        self.assertIn("without sudo", self.run_it(code=1))
        self.stand_in("id", "echo 1000")
        self.assertIn("Usage", self.run_it("--remove", code=2))
        self.assertIn("Usage", self.run_it("--uninstall", "now", code=2))
        self.assertIn("Usage", self.run_it("--help"))
        shutil.rmtree(self.source / "package")
        self.assertIn("full copy", self.run_it(code=1))
        self.assertEqual(list(self.home.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
