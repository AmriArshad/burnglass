"""scripts/check.sh must fail when any of its steps does. Here every step is a quick stand-in."""

import shutil
import signal
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from tests.support.signals import normal_signals

REPO = Path(__file__).resolve().parent.parent

# Writes down how it was called, and fails or hangs when it is the chosen one.
STAND_IN = """#!/bin/bash
call="$(basename "$0") $*"
echo "$call" >>"$CALLS"
case $call in $FAULT) echo "fault in: $call"; exit 1 ;; $HANG) echo $$ >>"$CALLS.pids"; exec sleep 60 ;; esac
case $call in "engine ps"*) echo 1234 ;; esac
exit 0
"""
# What a broken step looks like to the stand-ins, and the name that check.sh must print
QUICK = {
    "python3 -W error -m unittest*": "Python tests",
    "python3 scripts/scan_personal.py": "Personal data",
}
FULL = {
    "engine run*unittest*": "Python tests in the container",
    "engine run*lint_qml.py": "QML lint",
    "engine run*run.sh": "QML tests",
    "engine run*install-test.sh": "Install, update and remove",
    "screenshot.sh*settings.png": "The settings window",
    "screenshot.sh*claude-missing --saved 504x760 --fits*": "The drop-down fits short content",
    "screenshot.sh*popup.png": "The widget in a real panel",
    "python3*small_home*": "A made-up home",
    "screenshot.sh*small.png": "The drop-down fits a small history",
    "screenshot.sh*saved.png": "The drop-down ignores a saved height",
}


class Check(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name) / "repo"
        bin_folder = Path(holder.name) / "bin"
        for folder in (bin_folder, self.root / "scripts", self.root / "container"):
            folder.mkdir(parents=True)
        shutil.copy(REPO / "scripts/check.sh", self.root / "scripts")
        for path in (bin_folder / "python3", bin_folder / "engine", self.root / "scripts/screenshot.sh"):
            path.write_text(STAND_IN)
            path.chmod(0o755)
        for name in ("install.sh", "container/session.sh"):
            (self.root / name).write_text("true\n")
        self.calls = Path(holder.name) / "calls"
        self.temporary = Path(holder.name) / "tmp"
        self.temporary.mkdir()
        # Not the variables that git sets in a hook, or check.sh would change the real repo.
        self.environment = {
            "PATH": f"{bin_folder}:/usr/bin:/bin", "HOME": holder.name, "CALLS": str(self.calls),
            "TMPDIR": str(self.temporary), "BURNGLASS_ENGINE": "engine", "FAULT": "", "HANG": ""}
        subprocess.run(["git", "init", "-q", self.root], check=True, env=self.environment)

    def run_it(self, *options, **more):
        done = subprocess.run([self.root / "scripts/check.sh", *options], env=self.environment | more,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=50)
        return done.returncode, done.stdout

    def failures(self, said):
        return [line.removeprefix("FAILED: ") for line in said.splitlines() if line.startswith("FAILED: ")]

    def still_runs(self, pid):
        """A moment after the signal. An ended process can stay listed, as Z, until it is collected."""
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                if Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z":
                    return False
            except (FileNotFoundError, ProcessLookupError):
                return False
            time.sleep(0.02)
        return True

    def test_everything_runs(self):
        code, said = self.run_it()
        self.assertEqual(code, 0, said)
        self.assertIn("All checks passed.", said)
        for name in [*QUICK.values(), *FULL.values()]:
            self.assertEqual(said.count(f"== {name}\n"), 1, name)
        self.assertEqual(list(self.temporary.iterdir()), [])

    def test_every_step_can_fail(self):
        for fault, name in (QUICK | FULL).items():
            with self.subTest(name):
                code, said = self.run_it(FAULT=fault)
                self.assertEqual((code, self.failures(said)), (1, [name]), said)
                self.assertIn("fault in: ", said)
                self.assertNotIn("passed.", said)
        for fault, name in QUICK.items():
            with self.subTest(name, quick=True):
                code, said = self.run_it("--quick", FAULT=fault)
                self.assertEqual((code, self.failures(said)), (1, [name]), said)

    def test_all_faults_are_named(self):
        code, said = self.run_it(FAULT="*")
        # With every call failing, the engine has no image either.
        self.assertEqual((code, self.failures(said)), (1, ["container image", *QUICK.values()]), said)

    def test_broken_script(self):
        (self.root / "container/session.sh").write_text("if\n")
        code, said = self.run_it()
        self.assertEqual((code, self.failures(said)), (1, ["Syntax of container/session.sh"]), said)

    def test_missing_image(self):
        code, said = self.run_it(FAULT="engine image*")
        self.assertEqual((code, self.failures(said)), (1, ["container image"]), said)

    def test_a_lane_that_dies(self):
        script = self.root / "scripts/check.sh"
        text = script.read_text()
        for lane in ("host", "container", "qml", "plasma"):
            with self.subTest(lane):
                self.assertEqual(text.count(f"\n{lane}() {{\n"), 1)
                script.write_text(text.replace(f"\n{lane}() {{\n", f"\n{lane}() {{\n    kill -9 $BASHPID\n"))
                code, said = self.run_it()
                self.assertEqual((code, self.failures(said)), (1, [f"{lane} stopped early, or could not write down a failure"]), said)

    def test_a_failure_that_cannot_be_saved(self):
        # As on a full disk: the line with the failed step does not get into its file.
        (self.root / "scripts/screenshot.sh").write_text(
            '#!/bin/bash\ncase "$*" in *settings.png) for d in "$TMPDIR"/tmp.*; do mkdir "$d/qml.failed"; done; exit 1;; esac\n')
        code, said = self.run_it()
        self.assertEqual((code, self.failures(said)),
                         (1, ["qml stopped early, or could not write down a failure"]), said)

    def test_stopping_it_stops_everything(self):
        pids = Path(f"{self.calls}.pids")
        for stop in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(stop=stop):
                pids.unlink(missing_ok=True)
                # All four lanes hang in their first step.
                hang = "@(*unittest*|*lint_qml.py|screenshot.sh*popup.png)"
                process = subprocess.Popen(
                    ["bash", "-O", "extglob", self.root / "scripts/check.sh"], stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, env=self.environment | {"HANG": hang, "BASHOPTS": "extglob"},
                    preexec_fn=normal_signals)
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline and (
                        not pids.exists() or len(pids.read_text().split()) < 4):
                    time.sleep(0.02)
                hanging = pids.read_text().split()
                self.assertEqual(len(hanging), 4)
                process.send_signal(stop)
                self.assertNotIn(process.wait(20), (0, 1))
                for pid in hanging:
                    self.assertFalse(self.still_runs(pid), pid)
                self.assertIn("engine rm -f 1234", self.calls.read_text())
                self.assertEqual(list(self.temporary.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
