import json
import os
import random
import resource
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from tests.support import backend, log_tree
from burnglass import archive, store
from burnglass.contract import BurnglassError, DayUsage, Reply, Tokens, prompt_band

DAY, NEXT = "2027-01-10", "2027-01-11"
OPUS, OPUS_DATED, HAIKU = "claude-opus-4-1", "claude-opus-4-1-20250805", "claude-haiku-4-5"

# Child processes run a piece of code after this.
CHILD = """
import sys; sys.path.insert(0, sys.argv[1])
from burnglass import archive
from burnglass.contract import BurnglassError, Reply, Tokens
"""


def out(tokens, day=DAY, model=OPUS, band=0, replies=1):
    return DayUsage(day, model, Tokens(output=tokens), replies, band)


def counted(replies):
    """The slow and simple way to get what daily() must give."""
    kept = {}
    for r in replies:
        day, tokens = kept.get(r.key, (r.day, Tokens()))[0], r.tokens
        if r.key in kept:
            tokens = tokens.highest(kept[r.key][2])
        kept[r.key] = (day, r.model, tokens)
    sums = {}
    for day, model, tokens in kept.values():
        place = (day, model, prompt_band(tokens))
        old, count = sums.get(place, (Tokens(), 0))
        sums[place] = (old + tokens, count + 1)
    return [DayUsage(day, model, tokens, count, band)
            for (day, model, band), (tokens, count) in sorted(sums.items())]


class ArchiveCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.environment = {"HOME": folder.name, "XDG_DATA_HOME": str(self.home / "a ?%41#data"),
                            "CLAUDE_CONFIG_DIR": str(self.home / ".claude"), "TZ": "UTC"}
        patch = mock.patch.dict(os.environ, self.environment)
        patch.start()
        self.addCleanup(patch.stop)
        time.tzset()
        self.addCleanup(time.tzset)
        self.addCleanup(setattr, archive, "_marks_from", None)
        self.file = store.data_dir() / archive.FILE

    def child(self, code, **how):
        return subprocess.Popen([sys.executable, "-c", CHILD + code, str(backend.CODE)],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, **how)

    def fails(self, code, work, *args):
        with self.assertRaises(BurnglassError) as caught:
            work(*args)
        problem = caught.exception.problem
        self.assertEqual((problem.source, problem.code), ("archive", code))
        self.assertNotIn(str(self.home), problem.message)


class RepliesTest(ArchiveCase):
    def test_nothing_saved_is_not_the_same_as_empty(self):
        self.assertIsNone(archive.daily())
        self.assertEqual(archive.load_marks(), {})
        self.assertFalse(store.data_dir().exists())  # reading leaves no trace
        archive.add((), {})
        self.assertEqual(archive.daily(), [])

    def test_saves_all_fields_and_the_marks(self):
        tokens = Tokens(1, 20, 300, 4000, 50000)
        archive.add((Reply("ab", DAY, OPUS, tokens),), {"files": {"x": [1, "é"]}})
        self.assertEqual(archive.daily(), [DayUsage(DAY, OPUS, tokens, 1, 0)])
        self.assertEqual(archive.load_marks(), {"files": {"x": [1, "é"]}})

    def test_a_repeat_keeps_the_first_day_and_the_highest_of_each_field(self):
        archive.add((Reply("ab", NEXT, OPUS, Tokens(5, 1, 0, 0, 9)),), {})
        archive.add((Reply("ab", DAY, OPUS, Tokens(2, 3, 0, 0, 10)),), {})
        archive.add((Reply("ab", NEXT, OPUS, Tokens(5, 1, 0, 0, 9)),), {})
        self.assertEqual(archive.daily(), [DayUsage(NEXT, OPUS, Tokens(5, 3, 0, 0, 10), 1)])

    def test_the_whole_reply_moves_to_the_higher_band(self):
        low, high = Tokens(input=60_000, output=1), Tokens(cache_read=60_000, output=2)
        archive.add((Reply("ab", DAY, OPUS, low), Reply("cd", DAY, OPUS, Tokens(output=7))), {})
        archive.add((Reply("ab", DAY, OPUS, high),), {})
        self.assertEqual(archive.daily(), [
            out(7), DayUsage(DAY, OPUS, Tokens(60_000, 60_000, output=2), 1, 100_000)])
        archive.add((Reply("ab", DAY, OPUS, Tokens(input=200_000)),), {})
        self.assertEqual([(r.band, r.replies) for r in archive.daily()], [(0, 1), (200_000, 1)])

    def test_keys_that_look_alike_are_different(self):
        keys = ("ab", "AB", "a", "", "abab", "zz", "ab ")
        archive.add(tuple(Reply(key, DAY, OPUS, Tokens(output=1)) for key in keys), {})
        self.assertEqual(archive.daily(), [out(len(keys), replies=len(keys))])

    def test_the_same_as_counting_everything_again(self):
        chance, given = random.Random(6), []
        for _ in range(40):
            batch = tuple(
                Reply(f"{chance.randrange(150):04x}", chance.choice((DAY, NEXT)), OPUS,
                      Tokens(*(chance.choice((0, 7, 30_000, 90_000)) for _ in range(5))))
                for _ in range(chance.randrange(12)))
            given += batch
            archive.add(batch, {})
            self.assertEqual(archive.daily(), counted(given))

    def test_an_error_halfway_saves_nothing(self):
        archive.add((Reply("ab", DAY, OPUS, Tokens(1)),), {"n": 1})
        good = Reply("cd", DAY, OPUS, Tokens(1))
        for bad, marks in ((Reply("ef", "no day", OPUS, Tokens(1)), {}), (good, {"n": object()})):
            with self.assertRaises((ValueError, TypeError)):
                archive.add((good, bad), marks)
            self.assertEqual(archive.daily(), [DayUsage(DAY, OPUS, Tokens(1), 1)])
            self.assertEqual(archive.load_marks(), {"n": 1})

    def test_marks_of_another_archive_are_not_kept(self):
        archive.add((Reply("ab", DAY, OPUS, Tokens(1)),), {"read": "ab"})
        archive.load_marks()
        self.file.unlink()  # by the user, while a scan reads the logs
        archive.add((Reply("cd", DAY, OPUS, Tokens(1)),), {"read": "ab and cd"})
        self.assertEqual(archive.load_marks(), {})  # so the next scan finds "ab" again
        archive.add((), {"read": "ab and cd"})
        self.assertEqual(archive.load_marks(), {"read": "ab and cd"})

    def test_nothing_new_writes_nothing(self):
        archive.add((Reply("ab", DAY, OPUS, Tokens(1)),), {"n": 1})
        os.utime(self.file, (5, 5))
        archive.add((Reply("ab", DAY, OPUS, Tokens(1)),), {"n": 1})
        self.assertEqual(os.stat(self.file).st_mtime, 5)

    def test_only_this_user_can_read_it(self):
        old = os.umask(0)
        self.addCleanup(os.umask, old)
        archive.add((), {})
        self.assertEqual(self.file.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.file.parent.stat().st_mode & 0o777, 0o700)


class ImportTest(ArchiveCase):
    def test_the_higher_one_of_a_day_and_model_wins_whole(self):
        long = Tokens(input=150_000)
        archive.add((Reply("aa", DAY, OPUS, Tokens(output=10)), Reply("ab", DAY, OPUS, long),
                     Reply("ac", NEXT, OPUS, Tokens(output=10))), {})
        gained = archive.add_import("t3", "one", [
            out(150_009, replies=5), out(11, NEXT, replies=4), out(3, model=HAIKU)])
        self.assertEqual(gained, 2)
        # The first day of our own has more, over both bands together, and so stays as it is.
        self.assertEqual(archive.daily(), [
            out(3, model=HAIKU), out(10), DayUsage(DAY, OPUS, long, 1, 100_000),
            out(11, NEXT, replies=4)])

    def test_own_logs_that_come_later_replace_the_import_when_higher(self):
        archive.add_import("t3", "one", [out(100, replies=9)])
        self.assertEqual(archive.daily(), [out(100, replies=9)])
        archive.add((Reply("aa", DAY, OPUS, Tokens(output=60)),), {})
        self.assertEqual(archive.daily(), [out(100, replies=9)])
        archive.add((Reply("ab", DAY, OPUS, Tokens(output=40)),), {})
        self.assertEqual(archive.daily(), [out(100, replies=2)])  # equal: our own
        archive.add((Reply("ac", DAY, OPUS, Tokens(output=1)),), {})
        self.assertEqual(archive.daily(), [out(101, replies=3)])

    def test_other_ids_of_a_model_are_the_same_model(self):
        archive.add((Reply("aa", DAY, OPUS_DATED, Tokens(output=60)),), {})
        archive.add_import("t3", "one", [out(50), out(5, model=OPUS + "[1m]")])
        self.assertEqual(archive.daily(), [out(60, model=OPUS_DATED)])
        archive.add_import("t3", "two", [out(50), out(20, model=OPUS + "[1m]")])
        self.assertEqual(archive.daily(), [out(50), out(20, model=OPUS + "[1m]")])

    def test_a_file_counts_once_and_a_newer_one_does_not_add_to_it(self):
        self.assertEqual(archive.add_import("t3", "one", [out(4), out(6), out(5, NEXT)]), 2)
        self.assertEqual(archive.daily(), [out(10, replies=2), out(5, NEXT)])
        self.assertEqual(archive.add_import("t3", "one", [out(999)]), 0)
        self.assertEqual(archive.add_import("t3", "two", [out(9), out(8, NEXT)]), 1)
        self.assertEqual(archive.daily(), [out(10, replies=2), out(8, NEXT)])
        self.assertEqual(archive.add_import("other", "one", [out(12)]), 1)

    def test_an_empty_import_is_known_and_empty(self):
        self.assertEqual(archive.add_import("t3", "one", []), 0)
        self.assertEqual(archive.daily(), [])
        self.assertEqual(archive.load_marks(), {})


class FileTest(ArchiveCase):
    def every_use(self):
        return ((archive.daily,), (archive.load_marks,),
                (archive.add, (Reply("ee", DAY, OPUS, Tokens(1)),), {"n": 2}),
                (archive.add_import, "t3", "one", [out(5)]))

    def refused_and_untouched(self, code):
        before = self.file.read_bytes()
        for use in self.every_use():
            with self.subTest(use[0].__name__):
                self.fails(code, *use)
                self.assertEqual(self.file.read_bytes(), before)
                self.assertEqual([p.name for p in self.file.parent.iterdir()], [archive.FILE])

    def some_history(self):
        archive.add(tuple(Reply(f"{n:06x}", DAY, OPUS, Tokens(output=n)) for n in range(5000)),
                    {"n": 1})

    def test_a_damaged_file_is_reported_and_left_alone(self):
        self.some_history()
        good = self.file.read_bytes()
        self.assertGreater(len(good), 20 * 4096)
        for name, data in {
            "text": b"not a database " * 500,
            "one byte": b"x",
            "zeros": bytes(len(good)),
            "cut off": good[: len(good) // 2],
            "cut off in the first page": good[:1000],
            "no first page": bytes(4096) + good[4096:],
            "noise after the first page": good[:4096] + b"\xa5" * (len(good) - 4096),
        }.items():
            with self.subTest(name):
                self.file.write_bytes(data)
                self.refused_and_untouched("archive_unreadable")

    def test_a_file_of_another_program_is_left_alone(self):
        self.some_history()
        db = sqlite3.connect(self.file)
        db.execute("PRAGMA application_id = 1")  # else exactly like ours
        db.commit()
        db.close()
        self.refused_and_untouched("archive_unreadable")

    def test_impossible_values_are_a_damaged_file(self):
        self.some_history()
        db = sqlite3.connect(self.file)
        db.execute("UPDATE total SET day = -5")
        db.execute("UPDATE meta SET value = '[1' WHERE name = 'marks'")
        db.commit()
        db.close()
        self.fails("archive_unreadable", archive.daily)
        self.fails("archive_unreadable", archive.load_marks)

    def test_something_that_is_no_file(self):
        self.file.mkdir(parents=True)
        self.fails("archive_unreadable", archive.daily)
        self.fails("archive_unreadable", archive.load_marks)
        self.fails("archive_not_saved", archive.add, (), {})

    def test_an_empty_file_is_a_first_scan_that_was_cut_off(self):
        self.file.parent.mkdir(parents=True)
        self.file.touch()
        self.assertIsNone(archive.daily())
        self.assertEqual(archive.load_marks(), {})
        self.some_history()
        self.assertEqual(archive.load_marks(), {"n": 1})

    def test_versions(self):
        self.some_history()
        rows = archive.daily()
        more = (*archive._STEPS, ("ALTER TABLE total ADD COLUMN later INTEGER",
                                  "UPDATE meta SET value = '{\"n\":7}' WHERE name = 'marks'"))
        broken = (*archive._STEPS, ("DELETE FROM total", "no SQL"))
        with mock.patch.object(archive, "_STEPS", broken):
            self.fails("archive_unreadable", archive.daily)
        self.assertEqual(archive.daily(), rows)  # half an upgrade is none
        with mock.patch.object(archive, "_STEPS", more):
            self.assertEqual(archive.daily(), rows)
            self.assertEqual(archive.load_marks(), {"n": 7})
        self.refused_and_untouched("archive_newer")

    def test_without_sqlite(self):
        with mock.patch.object(archive, "sqlite3", None):
            for use in self.every_use():
                self.fails("sqlite_missing", *use)

    def test_a_full_disk_saves_nothing_and_loses_nothing(self):
        self.some_history()
        rows, limit = archive.daily(), self.file.stat().st_size + 8192

        def no_space():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))
        code = """
try: archive.add(tuple(Reply(f"f{n:07x}", "2027-01-10", "m", Tokens(1)) for n in range(5000)), {})
except BurnglassError as error: print(error.problem.code)
"""
        with self.child(code, preexec_fn=no_space) as full:
            self.assertEqual(full.communicate(timeout=60)[0], "archive_not_saved\n")
        self.assertEqual((archive.daily(), archive.load_marks()), (rows, {"n": 1}))


class ProcessesTest(ArchiveCase):
    def test_several_at_once(self):
        # Each writer adds its own replies and the shared ones, in many small steps.
        writer = """
me = int(sys.stdin.readline())
for n in range(60):
    archive.load_marks()
    archive.add((Reply(f"{me:02x}{n:04x}", "2027-01-10", "m", Tokens(output=1)),
                 Reply(f"ff{n:04x}", "2027-01-10", "m", Tokens(output=me))), {"by": me})
"""
        writers = [self.child(writer) for _ in range(4)]
        for me, process in enumerate(writers, 1):
            process.stdin.write(f"{me}\n")
            process.stdin.flush()
        last = 0
        while any(process.poll() is None for process in writers):
            total = sum(row.tokens.total for row in archive.daily() or [])
            self.assertGreaterEqual(total, last)
            last = total
        for process in writers:
            process.communicate()
            self.assertEqual(process.returncode, 0)
        self.assertEqual(archive.daily(), [out(4 * 60 + 60 * 4, model="m", replies=5 * 60)])

    def test_waits_for_another_process_but_not_forever(self):
        archive.add((), {})
        holder = self.child("""
with archive._open(writing=True) as db:
    # More than SQLite keeps in memory unless it is told to.
    db.execute("WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 60000) "
               "INSERT INTO import_file SELECT printf('%064d', i) FROM n")
    print("in", flush=True)
    sys.stdin.readline()
""")
        self.assertEqual(holder.stdout.readline(), "in\n")
        with mock.patch.object(archive, "WAIT", 0.2):
            self.fails("archive_busy", archive.add, (), {})
            self.assertEqual(archive.daily(), [])  # readers need not wait for a writer's work
        waiting = self.child("archive.add((), {'n': 1}); print('done')")
        with self.assertRaises(subprocess.TimeoutExpired):
            waiting.wait(0.7)
        holder.communicate("\n")
        self.assertEqual(waiting.communicate(timeout=30)[0], "done\n")

    def test_killed_at_any_moment(self):
        # Each step moves one mark and adds 300 replies with it. After a kill both must agree.
        code = """
print("go", flush=True)
while True:
    n = archive.load_marks().get("n", 0)
    archive.add(tuple(Reply(f"{n:08x}{i:04x}", "2027-01-10", "m", Tokens(output=1))
                      for i in range(300)), {"n": n + 1})
"""
        chance, seen, journals = random.Random(1), 0, 0
        journal = Path(f"{self.file}-journal")  # exists while a step is being written
        for _ in range(25):
            process = self.child(code)
            process.stdout.readline()
            time.sleep(chance.uniform(0, 0.06))
            give_up = time.monotonic() + 0.5
            while not journal.exists() and time.monotonic() < give_up:
                pass
            process.kill()
            process.communicate()
            journals += journal.exists()
            steps = archive.load_marks().get("n", 0)
            rows = archive.daily() or []
            self.assertEqual(sum(row.replies for row in rows), 300 * steps)
            self.assertGreaterEqual(steps, seen)
            seen = steps
        self.assertGreater(seen, 0)
        self.assertGreater(journals, 0, "no kill hit a write, so this tested nothing")


class WholeWayTest(ArchiveCase):
    def command(self, name):
        done = subprocess.run([sys.executable, backend.CODE / "main.py", name],
                              capture_output=True, text=True, check=True)
        doc = json.loads(done.stdout)
        self.assertEqual([p for p in doc["problems"] + doc["command_problems"]
                          if p["source"] in ("archive", "tokens")], [])
        self.assertNotIn(log_tree.SECRET, done.stdout)
        return doc

    def test_the_totals_outlive_the_logs(self):
        self.assertIsNone(self.command("history")["history"])
        tree = log_tree.build(self.home / ".claude")
        self.command("scan")
        history = self.command("history")["history"]
        expected = {}
        for (day, model), counts in tree.expected(ZoneInfo("UTC")).items():
            expected[day] = expected.get(day, 0) + sum(counts)
        self.assertEqual({d["day"]: d["tokens"]["total"] for d in history["days"]
                          if d["replies"]}, expected)

        # The logs are deleted, then come back under another name, as from a backup.
        shutil.move(tree.root / "projects", self.home / "backup")
        self.command("scan")
        self.assertEqual(self.command("history")["history"], history)
        shutil.move(self.home / "backup", tree.root / "projects" / "restored")
        self.command("scan")
        self.assertEqual(self.command("history")["history"], history)

    def test_no_text_names_or_paths_in_the_file(self):
        log_tree.build(self.home / ".claude")
        self.command("scan")
        archive.add_import(log_tree.SECRET, f"/made-up/{log_tree.SECRET}", [out(1)])
        data = self.file.read_bytes()
        self.assertIn(log_tree.BIG.encode(), data)  # not packed, so a search finds text
        for private in (log_tree.SECRET, "msg_sample", "req_sample", "made-up", str(self.home)):
            self.assertNotIn(private.encode(), data)
