"""Starts a program outside the group of processes that systemd keeps for Plasma's shell.

When the shell restarts or crashes, systemd ends everything in that group. A program with a scope
of its own goes on. docs/plan.md ("Signing in") says why that matters for `claude`.
"""

from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
from pathlib import Path

SYSTEMD = Path("/run/systemd/system")  # is there when systemd runs this computer
START_SECONDS = 10

# Runs inside the scope, before the program. It says through its input that the scope is there,
# waits for the answer, and becomes the program. Without an answer it ends and starts nothing.
_DOORKEEPER = 'echo ready >&0 && read -r answer && exec "$@" </dev/null'


def start(command: list[str], description: str, **options) -> subprocess.Popen:
    """As Popen with no input and a session of its own; in its own scope where that is possible.

    The program is started once at most, and its process number, output and exit code are its own.
    The description can be read by others on this computer, and goes to the system's log.
    """
    options |= {"start_new_session": True}
    return _start_in_scope(command, description, options) or subprocess.Popen(
        command, stdin=subprocess.DEVNULL, **options)


def _start_in_scope(
    command: list[str], description: str, options: dict
) -> subprocess.Popen | None:
    """None when there is no scope to have. Then the program was not started."""
    systemd_run = shutil.which("systemd-run") if SYSTEMD.is_dir() else None
    if systemd_run is None:
        return None
    # Without a description, systemd would log the whole command line. Without the last option, it
    # would replace a $ in the program's words. Versions before 254 do not know it: no scope then.
    words = [systemd_run, "--user", "--scope", "--quiet", "--collect", "--slice=app.slice",
             f"--description={description}", "--expand-environment=no", "--", "/bin/sh", "-c", _DOORKEEPER, "sh", *command]
    ours, theirs = socket.socketpair()
    with ours:
        with theirs:
            try:
                process = subprocess.Popen(words, stdin=theirs, **options)
            except OSError:
                return None
        ours.settimeout(START_SECONDS)
        try:
            # Nothing comes when systemd-run failed: its end closes the connection.
            if ours.recv(1):
                ours.sendall(b"go\n")
                return process
        except OSError:  # also when it takes too long
            pass
    # Nobody gave the answer, so the program did not start and cannot start any more.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait()
    if process.stdout:
        process.stdout.close()
    return None
