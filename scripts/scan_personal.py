#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Looks for personal data in the files, in every commit up to HEAD, and in commit messages.

It prints where a match is and what kind it is, never the match itself. To allow a harmless
match, use an obviously made-up value (user, example.com) instead of a new exception here.
"""

from __future__ import annotations

import re
import socket
import subprocess
import sys
from pathlib import Path

_NOREPLY = "69454043+AmriArshad@users.noreply.github.com"
# GitHub writes the public profile name on a squash merge, and commits it as itself.
AUTHORS = {("AmriArshad", _NOREPLY), ("Amri", _NOREPLY)}
COMMITTERS = AUTHORS | {("GitHub", "noreply@github.com")}
ALLOWED_EMAILS = {email for _, email in COMMITTERS}

TOKEN_PATTERNS = {
    "token": re.compile(
        rb"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}"
        rb"|xox[a-z]-[\w-]{10,}|eyJ[\w-]{15,}\.[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"
        rb"|(?i:bearer|(?:access|refresh|auth|api)[_-]?(?:token|key))[\"']?\s*[:= ]\s*[\"']?"
        rb"(?=[\w.-]*[0-9])[\w.-]{20,}"
    ),
    "home path": re.compile(
        rb"(?:/home/|/Users/|[A-Za-z]:\\+Users\\+)(?!(?:user|you|example)\b)[A-Za-z0-9_][\w.-]*"
        rb"|(?<![\w.])/roo[t]/"
    ),
}
TEXT_PATTERNS = {
    "email address": re.compile(
        rb"(?<![\w.+-])[A-Za-z0-9][\w.+-]*@(?!(?:[\w-]+\.)*example\.(?:com|org|net)\b)[A-Za-z0-9-]+"
        rb"(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"
    ),
    "computer name": re.compile(
        rb"(?<![\w.$/-])[A-Za-z][\w-]*\.(?:local|lan|home\.arpa|internal|localdomain)\b(?![\w/(-])"
        rb"|\b[a-z_][\w-]*@[A-Za-z][\w-]*:[~/]"
    ),
    "private address": re.compile(
        rb"(?<![\d.])(?:10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(?![\d.])"
    ),
    "session link": re.compile(rb"claude\.ai/code/session|(?i:^claude-session:)", re.M),
}


def own_name() -> dict[str, re.Pattern[bytes]]:
    """This computer's own name, when it is distinct enough to search for."""
    name = socket.gethostname().split(".")[0]
    if len(name) < 5 or name.lower() in ("localhost", "ubuntu", "debian", "archlinux", "burnglass"):
        return {}
    return {"name of this computer": re.compile(rb"(?i)\b" + re.escape(name.encode()) + rb"\b")}


def find(data: bytes) -> list[tuple[int, str]]:
    """(line, kind) of each match. Binary files get only the patterns that noise cannot match."""
    patterns = TOKEN_PATTERNS if b"\0" in data else TOKEN_PATTERNS | TEXT_PATTERNS | own_name()
    return sorted(
        (data.count(b"\n", 0, match.start()) + 1, kind)
        for kind, pattern in patterns.items()
        for match in pattern.finditer(data)
        if match.group().decode("latin-1") not in ALLOWED_EMAILS
    )


def git(root: Path, *args: str, feed: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(root), *args], input=feed, stdout=subprocess.PIPE, check=True
    ).stdout


def scan_files(root: Path) -> list[str]:
    """Tracked files as they are on disk, and new files that git does not ignore."""
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    found = []
    for name in sorted({n.decode() for n in names if n}):
        path = root / name
        if not path.is_file():
            continue  # deleted, not committed yet
        for line, kind in find(name.encode()) + find(path.read_bytes()):
            found.append(f"{name}:{line}: {kind}")
    return found


def scan_history(root: Path) -> list[str]:
    if git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise SystemExit("scan_personal: this clone is shallow, so the history cannot be checked")
    found = []
    for commit in git(root, "rev-list", "HEAD").decode().split():
        fields = git(root, "show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", commit)
        *people, message = fields.split(b"\0", 4)
        author, committer = [tuple(p.decode() for p in pair) for pair in (people[:2], people[2:])]
        if author not in AUTHORS or committer not in COMMITTERS:
            found.append(f"commit {commit[:12]}: not the project's commit identity")
        if re.search(rb"(?im)^co-authored-by:", message):
            found.append(f"commit {commit[:12]}: Co-Authored-By line")
        found += [f"commit {commit[:12]}, message line {n}: {kind}" for n, kind in find(message)]

    objects = [line.split(b" ", 1) for line in git(root, "rev-list", "--objects", "HEAD").splitlines()]
    names = {entry[0]: entry[1].decode() for entry in objects if len(entry) == 2 and entry[1]}
    stream = git(root, "cat-file", "--batch", feed=b"".join(key + b"\n" for key in names))
    at = 0
    while at < len(stream):
        end = stream.index(b"\n", at)
        key, kind_of_object, size = stream[at:end].split()
        data = stream[end + 1 : end + 1 + int(size)]
        at = end + 2 + int(size)
        if kind_of_object == b"blob":
            name = names[key]
            for line, kind in find(name.encode()) + find(data):
                found.append(f"history, {name} ({key.decode()[:12]}):{line}: {kind}")
    return found


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    found = scan_files(root) + scan_history(root)
    print("\n".join([*found, f"scan_personal: {len(found)} problems"]))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
