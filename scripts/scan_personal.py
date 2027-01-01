#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Looks for personal data in the files, in every commit up to HEAD, and in commit messages.

It prints where a match is and what kind it is, and not the match, unless that is in the name of
a file. To allow a harmless match, use an obviously made-up value (user, example.com) instead of
a new exception here.
"""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import zlib
from collections.abc import Iterator
from pathlib import Path

_NOREPLY = "69454043+AmriArshad@users.noreply.github.com"
# GitHub writes the public profile name on a squash merge, and commits it as itself.
OWNER = {("AmriArshad", _NOREPLY), ("Amri", _NOREPLY)}
GITHUB = ("GitHub", "noreply@github.com")
# The address that GitHub gives to everyone who wants to hide the real one.
HIDDEN_ADDRESS = re.compile(r"[\w.+-]+(?:\[bot\])?@users\.noreply\.github\.com", re.ASCII)
IDENTITY_HELP = f"""
Commits are public, so their address must be the one that GitHub gives you to hide your own. Find
it on GitHub under Settings, Emails. Set it in this folder, then write your commits again with it:
  git config user.email "NUMBER+NAME@users.noreply.github.com"
  git rebase origin/main --exec "git commit --amend --no-edit --reset-author"
The owner of this project uses the name AmriArshad and the address {_NOREPLY}."""

TOKEN_PATTERNS = {
    "token": re.compile(
        rb"sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}"
        rb"|xox[a-z]-[\w-]{10,}|eyJ[\w-]{15,}\.[\w-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY"
        rb"|(?i:bearer|(?:access|refresh|auth|api)[_-]?(?:token|key))[\"']?\s*[:= ]\s*[\"']?"
        rb"(?=[\w.-]*[0-9])[\w.-]{20,}"
    ),
    "home path": re.compile(
        rb"(?:/home/|/Users/|[A-Za-z]:\\+Users\\+)(?!(?:user|you|example)\b)[A-Za-z0-9_][\w.-]*"
        rb"|(?<![\w.])/roo[t]/|/run/media/(?!(?:user|you|example)\b)\w"
        # The same as Claude Code writes it in the name of a project's folder
        rb"|(?<![\w-])(?:[A-Za-z]-)?-(?:home|Users|run-media)-(?!(?:user|you|example)\b)\w"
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
    "session link": re.compile(
        rb"claude\.ai/(?:code/session|chat/\w)|(?i:^claude-session:)"
        rb"|(?<![A-Za-z0-9])session_(?=[A-Za-z]*\d)[A-Za-z0-9]{16,}", re.M
    ),
}


def own_name() -> dict[str, re.Pattern[bytes]]:
    """This computer's own name, when it is distinct enough to search for."""
    name = socket.gethostname().split(".")[0]
    if len(name) < 5 or name.lower() in ("localhost", "ubuntu", "debian", "archlinux", "burnglass"):
        return {}
    return {"name of this computer": re.compile(rb"(?i)\b" + re.escape(name.encode()) + rb"\b")}


def png_text(data: bytes) -> bytes:
    """The notes inside a PNG picture, such as its author."""
    notes, at = [], 8
    while at + 8 <= len(data):
        size, kind = int.from_bytes(data[at : at + 4]), data[at + 4 : at + 8]
        note = data[at + 8 : at + 8 + size]
        at += size + 12
        if kind == b"zTXt":
            word, _, packed = note.partition(b"\0")
            note = word + b"\0" + _unpack(packed[1:])
        elif kind == b"iTXt":
            word, _, rest = note.partition(b"\0")
            start = rest.find(b"\0", rest.find(b"\0", 2) + 1) + 1  # after two more names
            text = rest[start:]
            note = word + b"\0" + (_unpack(text) if rest[:1] == b"\1" else text)
        elif kind not in (b"tEXt", b"eXIf"):
            continue
        notes.append(note.replace(b"\0", b" "))
    return b"\n".join(notes)


def _unpack(packed: bytes) -> bytes:
    try:
        return zlib.decompressobj().decompress(packed, 1_000_000)
    except zlib.error:
        return b""


def find(data: bytes) -> list[tuple[int, str]]:
    """(line, kind) of each match. Binary files get only the patterns that noise cannot match."""
    every = TOKEN_PATTERNS | TEXT_PATTERNS | own_name()
    found = _matches(TOKEN_PATTERNS if b"\0" in data else every, data)
    if data.startswith(b"\x89PNG\r\n"):
        found += [(1, kind) for _, kind in _matches(every, png_text(data))]
    return sorted(found)


def _matches(patterns: dict[str, re.Pattern[bytes]], data: bytes) -> list[tuple[int, str]]:
    return [
        (data.count(b"\n", 0, match.start()) + 1, kind)
        for kind, pattern in patterns.items()
        for match in pattern.finditer(data)
        if not is_hidden(match.group().decode("latin-1"))
    ]


def is_hidden(address: str) -> bool:
    """True for an address that says no more than a GitHub name."""
    return address == GITHUB[1] or HIDDEN_ADDRESS.fullmatch(address) is not None


def check_person(name: str, address: str, role: str) -> Iterator[str]:
    """What is wrong with the author, committer or tagger. Never says the name or address."""
    owner_names = {n.lower() for n, _ in OWNER}
    login = address.split("@")[0].split("+")[-1].lower()
    if (name, address) == GITHUB and role == "committer":
        return
    if not HIDDEN_ADDRESS.fullmatch(address):
        yield f"the {role}'s address may be a real one"
    elif (name.lower() in owner_names or login in owner_names) and (name, address) not in OWNER:
        yield f"the {role} is not the project's identity for the owner"
    for _, kind in find(name.encode()):
        yield f"the {role}'s name: {kind}"


def git(root: Path, *args: str, feed: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(root), *args], input=feed, stdout=subprocess.PIPE, check=True
    ).stdout


def scan_name(name: bytes) -> list[str]:
    return [f"{name.decode(errors='replace')}: {kind} in the name" for _, kind in find(name)]


def scan_files(root: Path) -> list[str]:
    """Tracked files as they are on disk, and new files that git does not ignore."""
    names = git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard").split(b"\0")
    found = []
    for name in sorted({n for n in names if n}):
        path = root / os.fsdecode(name)
        if not path.is_file():
            continue  # deleted, not committed yet
        found += scan_name(name)
        for line, kind in find(path.read_bytes()):
            found.append(f"{name.decode(errors='replace')}:{line}: {kind}")
    return found


def scan_history(root: Path) -> list[str]:
    if git(root, "rev-parse", "--is-shallow-repository").strip() == b"true":
        raise SystemExit("scan_personal: this clone is shallow, so the history cannot be checked")
    found = []
    for commit in git(root, "rev-list", "HEAD").decode().split():
        fields = git(root, "show", "-s", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B", commit)
        *people, message = fields.split(b"\0", 4)
        author, address, committer, commit_address = (p.decode(errors="replace") for p in people)
        where = f"commit {commit[:12]}"
        found += [f"{where}: {x}" for x in check_person(author, address, "author")]
        found += [f"{where}: {x}" for x in check_person(committer, commit_address, "committer")]
        if re.search(rb"(?im)^co-authored-by:", message):
            found.append(f"{where}: Co-Authored-By line")
        found += [f"{where}, message line {n}: {kind}" for n, kind in find(message)]

    # Every name that a file ever had. The list of objects below has one name for each content.
    log = ("-c", "log.showRoot=true", "log", "-m", "--no-renames", "--format=", "--name-only", "-z")
    paths = {name.lstrip(b"\n") for name in git(root, *log, "HEAD").split(b"\0")}
    found += [f"history, {text}" for name in sorted(paths) for text in scan_name(name)]

    objects = [line.split(b" ", 1) for line in git(root, "rev-list", "--objects", "HEAD").splitlines()]
    names = {entry[0]: entry[1].decode(errors="replace")
             for entry in objects if len(entry) == 2 and entry[1]}
    for key, kind_of_object, data in read_objects(root, names):
        if kind_of_object == b"blob":
            for line, kind in find(data):
                found.append(f"history, {names[key]} ({key.decode()[:12]}):{line}: {kind}")
    return found


def scan_tags(root: Path) -> list[str]:
    """Tags with a message are pushed on their own, so look at all of them."""
    found = []
    listed = git(root, "for-each-ref", "--format=%(objecttype) %(objectname) %(refname:strip=2)", "refs/tags")
    for line in listed.splitlines():
        kind_of_object, key, name = line.split(b" ", 2)
        where = f"tag {name.decode(errors='replace')}"
        found += [f"{where}: {kind} in the name" for _, kind in find(name)]
        if kind_of_object != b"tag":
            continue
        head, _, message = git(root, "cat-file", "tag", key.decode()).partition(b"\n\n")
        tagger = re.search(rb"(?m)^tagger (.*?) ?<([^>\n]*)>", head)
        if tagger:
            person = [part.decode(errors="replace") for part in tagger.groups()]
            found += [f"{where}: {x}" for x in check_person(*person, "tagger")]
        found += [f"{where}, message line {n}: {kind}" for n, kind in find(message)]
    return found


def read_objects(root: Path, keys: dict[bytes, str]) -> Iterator[tuple[bytes, bytes, bytes]]:
    """(key, type, content) of each object."""
    stream = git(root, "cat-file", "--batch", feed=b"".join(key + b"\n" for key in keys))
    at = 0
    while at < len(stream):
        end = stream.index(b"\n", at)
        key, kind, size = stream[at:end].split()
        yield key, kind, stream[end + 1 : end + 1 + int(size)]
        at = end + 2 + int(size)


def main() -> int:
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    found = scan_files(root) + scan_history(root) + scan_tags(root)
    print("\n".join([*found, f"scan_personal: {len(found)} problems"]))
    if any("address may be" in text or "identity for the owner" in text for text in found):
        print(IDENTITY_HELP)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
