import json
import os
import tempfile
import time
import tracemalloc
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tests.support import backend  # noqa: F401
from tests.support.log_tree import BIG, SECRET, SMALL, assistant, build
from tests.support.t3_cache import Cache, reply
from burnglass import archive, cli, t3import, tokens
from burnglass.contract import BurnglassError, DayUsage, Reply, Tokens, prompt_band

NOON = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)
AT = NOON.timestamp() * 1000
DAY, NEXT = "2026-03-10", "2026-03-11"
DAY_MS = 86_400_000
OPUS = "claude-opus-4-1"


def write_logs(root):
    """The usual made-up logs, plus what matters for an import."""
    build(root)

    def line(number, counts, model=BIG, **usage):
        entry = assistant(NOON.replace(month=4, minute=number), number, model, counts)
        entry["message"]["usage"] |= usage
        return entry

    def advisor(model, count):
        return {"type": "advisor_message", "model": model, "input_tokens": count, "output_tokens": 3}

    no_id = line(7, (5, 0, 0, 0, 5))
    del no_id["requestId"], no_id["message"]["id"]
    one_id = line(8, (6, 0, 0, 0, 6))
    del one_id["requestId"]
    lines = [
        line(20, (1, 99_999, 0, 0, 5)),  # exactly 100,000, so still the lowest band
        line(21, (1, 99_999, 0, 1, 5)),
        line(22, (1, 150_000, 20_000, 30_000, 5)),
        line(23, (10, 0, 0, 0, 10), iterations=[
            {"type": "message", "model": BIG, "input_tokens": 10, "output_tokens": 10},
            advisor(SMALL, 60_000), advisor(SMALL, 60_000), advisor("claude-made-up-9", 7)]),
        line(24, (3, 0, 0, 400, 30), speed="fast"),
        line(25, (4, 0, 0, 0, 40), "us.anthropic.claude-opus-4-1-20250805-v1:0"),
        no_id, one_id,
    ]
    (root / "projects" / "more.jsonl").write_text(
        "".join(json.dumps(x) + "\n" for x in lines)
        + json.dumps(line(29, (7, 0, 0, 0, 70))), encoding="utf-8")  # no line break yet


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        patch = mock.patch.dict(os.environ, {
            "HOME": folder.name, "XDG_DATA_HOME": str(self.home / "data"), "TZ": "UTC"})
        patch.start()
        self.addCleanup(time.tzset)
        self.addCleanup(patch.stop)
        for name in ("T3CODE_HOME", "CLAUDE_CONFIG_DIR"):
            os.environ.pop(name, None)
        time.tzset()
        self.file = self.home / "cache.json"

    def zone(self, rule):
        os.environ["TZ"] = rule
        time.tzset()

    def cache(self, *replies, version=23, tail=()):
        cache = Cache(version)
        cache.files["/made-up/log.jsonl"] = cache.entry(
            [cache.row(x) for x in replies], [cache.row(x) for x in tail])
        return cache

    def load(self, *replies, **options):
        return t3import.import_history(self.cache(*replies, **options).write(self.file))

    def fails(self, code, path=None):
        with self.assertRaises(BurnglassError) as caught:
            t3import.import_history(path or self.file)
        problem = caught.exception.problem
        self.assertEqual((problem.source, problem.code), ("import", code))
        self.assertNotIn(str(self.home), problem.message)
        return problem.message

    def outputs(self):
        return {row.day: row.tokens.output for row in archive.daily()}


class SameAsOurReaderTest(Case):
    def test_every_version_in_every_zone(self):
        logs = self.home / "claude"
        write_logs(logs)
        for version in t3import.VERSIONS:
            for zone in ("UTC0", "Europe/Amsterdam", "America/Los_Angeles"):
                with self.subTest(version=version, zone=zone):
                    self.zone(zone)
                    os.environ["XDG_DATA_HOME"] = str(self.home / f"{version}{zone[:3]}")
                    cache = Cache(version).add_logs(logs)
                    result = t3import.import_history(cache.write(self.file))
                    sums = {}
                    for r in tokens.scan(logs, {}).replies:
                        place = (r.day, r.model, prompt_band(r.tokens))
                        old, count = sums.get(place, (Tokens(), 0))
                        sums[place] = (old + r.tokens, count + 1)
                    expected = [DayUsage(day, model, total, count, band)
                                for (day, model, band), (total, count) in sorted(sums.items())]
                    self.assertEqual(archive.daily(), expected)
                    days = [row.day for row in expected]
                    self.assertEqual(result, {"days_added": len(set(days)), "first_day": days[0],
                                              "last_day": days[-1]})

    def test_the_cases_above_are_really_there(self):
        logs = self.home / "claude"
        write_logs(logs)
        files = Cache().add_logs(logs).files.values()
        rows = [row for entry in files for row in entry["r"]]
        self.assertTrue(any(len(row) == 3 for row in rows))  # a fork
        self.assertTrue(any(len(row) == 14 for row in rows))  # one-hour writes
        self.assertTrue(any(entry["t"] for entry in files))  # an open last line
        t3import.import_history(Cache().add_logs(logs).write(self.file))
        self.assertEqual({row.band for row in archive.daily()}, {0, 100_000, 200_000})


class OverlapTest(Case):
    def test_the_same_file_twice_adds_nothing(self):
        first = self.load(reply(AT, 10))
        before = archive.daily()
        self.assertEqual(first, {"days_added": 1, "first_day": DAY, "last_day": DAY})
        self.assertEqual(t3import.import_history(self.file), first | {"days_added": 0})
        self.assertEqual(archive.daily(), before)

    def test_own_logs_are_not_added_to(self):
        logs = self.home / "claude"
        build(logs)
        result = tokens.scan(logs, {})
        archive.add(result.replies, result.marks)
        before = archive.daily()
        got = t3import.import_history(Cache().add_logs(logs).write(self.file))
        self.assertEqual(got["days_added"], 0)
        self.assertEqual(archive.daily(), before)

    def test_snapshots_months_apart_in_either_order(self):
        # T3 Code has dropped the first days of the old one and part of the next.
        old = [reply(AT, 1, "a"), reply(AT + DAY_MS, 2, "b"), reply(AT + DAY_MS, 3, "c")]
        new = [reply(AT + DAY_MS, 3, "c"), reply(AT + 90 * DAY_MS, 4, "d")]
        for name, order in {"forward": (old, new), "backward": (new, old)}.items():
            with self.subTest(name):
                os.environ["XDG_DATA_HOME"] = str(self.home / name)
                for replies in order:
                    self.load(*replies)
                self.assertEqual(self.outputs(), {DAY: 1, NEXT: 5, "2026-06-08": 4})

    def test_repeats_count_once_with_the_highest_counts_and_first_time(self):
        cache = self.cache(reply(AT, 5, fresh=9), tail=[reply(AT + 1, 8, fresh=7)])
        cache.files["/made-up/moved.jsonl"] = cache.entry([cache.row(reply(AT - DAY_MS, 6))])
        t3import.import_history(cache.write(self.file))
        self.assertEqual(archive.daily(), [
            DayUsage("2026-03-09", OPUS, Tokens(input=9, output=8), 1)])


    def test_replies_without_ids(self):
        cache = self.cache(reply(AT, 5, None), reply(AT, 6, None), reply(AT + 1, 5, None))
        copy = cache.entry([cache.row(reply(AT, 5, None))])
        cache.files["/made-up/fork.jsonl"] = copy
        t3import.import_history(cache.write(self.file))
        self.assertEqual(archive.daily(), [DayUsage(DAY, OPUS, Tokens(output=16), 3)])

    def test_names_that_no_model_has(self):
        self.load(reply(AT, 5), *(reply(AT, 1, x, x) for x in ("", "<synthetic>", "a\nb")))
        self.assertEqual([(row.model, row.tokens.output) for row in archive.daily()], [(OPUS, 5)])


class OneHourMarkTest(Case):
    """T3 Code keeps old rows that do not say which cache writes were for an hour."""

    def copies(self, key):
        marked = reply(AT, 5, key, fresh=10, read=30_000, write=60_000, hour=60_000)
        return marked, marked | {"hour": 0}

    def check(self, *logs):
        """The logs hold copies of one reply. In band 0 only when the write counts once."""
        right = [DayUsage(DAY, OPUS, Tokens(10, 30_000, 0, 60_000, 5), 1)]
        os.environ["XDG_DATA_HOME"] = tempfile.mkdtemp(dir=self.home)
        cache = Cache()
        for number, rows in enumerate(logs):
            cache.files[f"/made-up/{number}"] = cache.entry([cache.row(x) for x in rows])
        t3import.import_history(cache.write(self.file))
        self.assertEqual(archive.daily(), right)

    def test_copies_in_one_file(self):
        for key in ("msg:req", None, "msg:req:advisor:0"):
            marked, unmarked = self.copies(key)
            for logs in ([marked], [unmarked]), ([unmarked], [marked]), ([marked, unmarked],):
                with self.subTest(key=key, logs=logs):
                    self.check(*logs)

    def test_copies_in_the_base_and_its_changes(self):
        for first, second in (self.copies("a"), self.copies("a")[::-1]):
            self.cache(second).write(self.home / "cache.json.changes")
            self.check([first])

    def test_copies_in_files_of_two_versions(self):
        folder = self.home / ".t3/userdata"
        folder.mkdir(parents=True)
        marked, unmarked = self.copies("a")
        self.cache(marked).write(folder / "usage-scan-cache-v23.json")
        self.cache(unmarked, version=18).write(folder / "usage-scan-cache-v18.json")
        t3import.import_history(None)
        self.assertEqual(archive.daily(), [
            DayUsage(DAY, OPUS, Tokens(10, 30_000, 0, 60_000, 5), 1)])

    def test_calls_of_an_advisor_are_split_after_they_are_joined(self):
        def call(number, write, hour):
            return reply(AT, 1, f"a:advisor:{number}", write=write, hour=hour)
        self.load(call(0, 50, 0), call(0, 50, 20), call(1, 7, 7), call(2, 9, 0))
        self.assertEqual(archive.daily(), [
            DayUsage(DAY, OPUS, Tokens(0, 0, 39, 27, 3), 1)])

    def test_own_logs_are_not_replaced(self):
        marked, unmarked = self.copies("a")
        own = Reply("aa", DAY, OPUS, Tokens(10, 30_000, 0, 60_000, 5))
        archive.add((own,), {})
        cache = self.cache(unmarked)
        cache.files["/made-up/fork.jsonl"] = cache.entry([cache.row(marked)])
        self.assertEqual(t3import.import_history(cache.write(self.file))["days_added"], 0)
        self.assertEqual(archive.daily(), [DayUsage(DAY, OPUS, own.tokens, 1)])


class ChangesTest(Case):
    def setUp(self):
        super().setUp()
        self.changes = self.home / "cache.json.changes"
        self.cache(reply(AT, 5, "a"), reply(AT, 1, "b")).write(self.file, baseId="x")
        # Another table of models than in the base
        later = self.cache(reply(AT, 1, "z", SMALL), reply(AT, 7, "b"), reply(AT + DAY_MS, 2, "c"))
        later.write(self.changes, baseId="x")

    def test_both_files_count_whichever_is_chosen(self):
        for path in (self.file, self.changes):
            os.environ["XDG_DATA_HOME"] = str(self.home / f"data {path.name}")
            t3import.import_history(path)
            self.assertEqual([(r.day, r.model, r.tokens.output) for r in archive.daily()], [
                (DAY, SMALL, 1), (DAY, OPUS, 12), (NEXT, OPUS, 2)])

    def test_new_changes_make_it_a_new_file(self):
        t3import.import_history(self.file)
        self.cache(reply(AT + 2 * DAY_MS, 3, "d")).write(self.changes, baseId="x")
        self.assertEqual(t3import.import_history(self.file)["days_added"], 1)

    def test_one_of_them_is_enough(self):
        self.file.unlink()
        self.assertEqual(t3import.import_history(self.changes)["days_added"], 2)
        self.changes.unlink()
        self.fails("import_not_found", self.changes)

    def test_damaged_changes_are_not_hidden(self):
        self.changes.write_text("{")
        self.fails("import_damaged")


class UsualPlaceTest(Case):
    def folder(self, home):
        folder = self.home / home / "userdata"
        folder.mkdir(parents=True)
        return folder

    def usual(self):
        return t3import.import_history(None)["first_day"]

    def test_home_folder_and_its_setting(self):
        for name, day in ((".t3", 0), ("own", 1), ("tilde", 2)):
            self.cache(reply(AT + day * DAY_MS, 1)).write(
                self.folder(name) / "usage-scan-cache-v23.json")
        self.assertEqual(self.usual(), DAY)
        os.environ["T3CODE_HOME"] = f" {self.home / 'own'} "
        self.assertEqual(self.usual(), NEXT)
        os.environ["T3CODE_HOME"] = "~/tilde"
        self.assertEqual(self.usual(), "2026-03-12")
        os.environ["T3CODE_HOME"] = str(self.home / "nothing")
        with self.assertRaises(BurnglassError):
            self.usual()

    def test_linked_files_and_folders(self):
        self.cache(reply(AT, 1)).write(self.file)
        link = self.home / "link.json"
        link.symlink_to(self.file)
        self.assertEqual(t3import.import_history(link)["first_day"], DAY)
        (self.folder("real") / "usage-scan-cache-v23.json").symlink_to(self.file)
        (self.home / ".t3").symlink_to(self.home / "real")
        self.assertEqual(self.usual(), DAY)

    def test_nothing_there(self):
        for make in ((self.home / ".t3").touch, (self.home / ".t3").unlink, lambda: self.folder(".t3"), lambda: (
                self.home / ".t3/userdata/usage-summary-cache.json").write_text("{}")):
            make()
            with self.assertRaises(BurnglassError) as caught:
                t3import.import_history(None)
            self.assertEqual(caught.exception.problem.code, "import_not_found")

    def test_an_older_file_beside_the_newest_joins_it(self):
        folder = self.folder(".t3")
        self.cache(reply(AT, 1, "a"), reply(AT, 2, "b")).write(folder / "usage-scan-cache-v23.json")
        # As text v9 comes after v23, and too old files must not stop the import.
        (folder / "usage-scan-cache-v9.json").write_text("damaged")
        (folder / "usage-scan-cache.json").write_text("damaged")
        self.cache(reply(AT, 2, "b"), reply(AT, 4, "c"), version=21).write(
            folder / "usage-scan-cache-v21.json")
        self.usual()
        self.assertEqual(self.outputs(), {DAY: 7})

    def test_a_newer_version_stops_it_also_beside_an_older_one(self):
        folder = self.folder(".t3")
        self.cache(reply(AT, 1)).write(folder / "usage-scan-cache-v23.json")
        self.cache(reply(AT, 1), version=24).write(folder / "usage-scan-cache-v24.json")
        with self.assertRaises(BurnglassError) as caught:
            t3import.import_history(None)
        self.assertEqual(caught.exception.problem.code, "import_unsupported")
        self.assertIsNone(archive.daily())


class RefusedTest(Case):
    def tearDown(self):
        self.assertIsNone(archive.daily())  # a refused file leaves nothing behind

    def test_versions(self):
        self.cache(reply(AT, 1), version=24).write(self.file)
        self.assertIn("newer", self.fails("import_unsupported"))
        self.cache(reply(AT, 1), version=12).write(self.file)
        self.assertIn("too old", self.fails("import_unsupported"))
        # Newer and also another shape: that is not damage.
        for files in ([], {"a": 1}, {"a": {"p": "claude", "rows": []}}):
            self.file.write_text(json.dumps({"files": files, "version": 24}))
            self.fails("import_unsupported")

    def test_other_json_is_not_from_t3_code(self):
        for text in ('{}', '{"version":23}', '{"files":{}}', '{"files":{},"version":"23"}',
                     '{"files":{},"version":true}', '{"files":[],"version":23.0}'):
            self.file.write_text(text)
            self.fails("import_not_t3")

    def test_cut_off_anywhere(self):
        whole = json.dumps(self.cache(reply(AT, 1)).document())
        for length in range(len(whole)):
            self.file.write_text(whole[:length])
            self.fails("import_damaged")

    def test_not_json(self):
        good = json.dumps(self.cache(reply(AT, 1)).document()).encode()
        for data in (b"SQLite format 3\0\xff\xfe", b"\x89PNG\r\n", b"hello", b"[1,2]", b"3", good + b"x",
                     good.replace(b'"files"', b'files'), good.replace(b"msg:req", b"\xff"),
                     good.replace(b'"models"', b'5'), b'{"a":' + b"[" * 200_000,
                     b'{"version":' + b"9" * 9000 + b"}"):
            with self.subTest(data[:20]):
                self.file.write_bytes(data)
                self.fails("import_damaged")

    def test_broken_rows_refuse_the_whole_file(self):
        good = self.cache(reply(AT, 1, hour=2, write=2))
        row = good.files["/made-up/log.jsonl"]["r"][0]
        bad = [row[:at] + [value] + row[at + 1:] for at, value in (
            (0, "x"), (0, None), (0, True), (1, 99), (1, -1), (1, 1.0), (3, -1), (4, 1.5),
            (5, None), (6, 10**13), (8, 7), (13, "x"))]
        for rows in (*([x] for x in bad), [row[:10]], [["/made-up/log.jsonl", 0, 1]], [5], 5, None):
            with self.subTest(rows):
                good.files["/made-up/log.jsonl"]["r"] = rows
                good.write(self.file)
                self.fails("import_damaged")
        good.files["/made-up/log.jsonl"] = good.entry([row], t=None)
        good.write(self.file)
        self.fails("import_damaged")
        for models in (None, "ab", [1, 2]):
            self.cache(reply(AT, 1)).write(self.file, models=models)
            self.fails("import_damaged")
        self.cache().write(self.file, files=[])
        self.fails("import_damaged")

    def test_no_claude_replies(self):
        Cache().write(self.file)
        self.fails("import_empty")
        self.load_fails_empty(reply(AT, 5, model="<synthetic>"))
        self.load_fails_empty(reply(AT, 0))

    def load_fails_empty(self, one):
        self.cache(one).write(self.file)
        self.fails("import_empty")

    def test_files_that_cannot_be_opened(self):
        self.fails("import_not_found")
        self.fails("import_unreadable", self.home)
        os.mkfifo(self.file)
        self.fails("import_unreadable")
        self.file.unlink()
        self.cache(reply(AT, 1)).write(self.file)
        with mock.patch("builtins.open", side_effect=PermissionError("private")):
            self.fails("import_unreadable")

    def test_too_large(self):
        with open(self.file, "wb") as file:
            file.truncate(t3import.LARGEST_FILE + 1)
        self.fails("import_too_large")


class DatesTest(Case):
    def test_impossible_dates_are_left_out_and_reported(self):
        future = (time.time() + 400 * 86400) * 1000
        for at in (0, -1, 1e300, float("nan"), 1_600_000_000_000, future):
            with self.subTest(at):
                os.environ["XDG_DATA_HOME"] = str(self.home / f"data {at}")
                result = self.load(reply(AT, 5, "a"), reply(at, 7, "b"))
                self.assertEqual([p.code for p in result.pop("problems")], ["bad_date"])
                self.assertEqual(result, {"days_added": 1, "first_day": DAY, "last_day": DAY})
                self.assertEqual(self.outputs(), {DAY: 5})

    def test_only_impossible_dates(self):
        result = self.load(reply(0, 7))
        self.assertEqual(result["first_day"], None)
        self.assertEqual(len(result["problems"]), 1)
        self.assertIsNone(archive.daily())

    def test_the_same_file_counts_in_full_when_our_clock_is_right_again(self):
        self.cache(reply(AT, 5, "a"), reply(AT + 9 * DAY_MS, 7, "b")).write(self.file)
        with mock.patch("time.time", return_value=AT / 1000):
            self.assertIn("problems", t3import.import_history(self.file))
        self.assertEqual(t3import.import_history(self.file)["days_added"], 1)
        self.assertEqual(self.outputs(), {DAY: 5, "2026-03-19": 7})


class PiecesTest(Case):
    def test_where_the_pieces_end_does_not_matter(self):
        logs = self.home / "claude"
        write_logs(logs)
        Cache().add_logs(logs).write(self.file)
        text = json.dumps(json.loads(self.file.read_text()), indent=1, ensure_ascii=False)
        self.file.write_text(text.replace("/made-up/", "/é\U0001f525/"), encoding="utf-8")
        with open(self.file, "rb") as file:
            whole = t3import._read(file)
        self.assertGreater(len(whole), 10)
        for size in (1, 2, 3, 7, 64, 1000):
            with mock.patch.object(t3import, "CHUNK", size), open(self.file, "rb") as file:
                self.assertEqual(t3import._read(file), whole)

    def test_a_large_file_is_not_held_in_memory_whole(self):
        cache = self.cache(reply(AT, 5))
        row = cache.files["/made-up/log.jsonl"]["r"][0]
        for number in range(100):
            cache.files[f"/made-up/{number}"] = cache.entry([row] * 1000)
        cache.write(self.file)
        del cache
        size = self.file.stat().st_size
        self.assertGreater(size, 5 << 20)
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        with mock.patch.object(t3import, "CHUNK", 1 << 16):
            t3import.import_history(self.file)
        self.assertLess(tracemalloc.get_traced_memory()[1], size / 2)

    def test_one_endless_value_is_refused(self):
        self.file.write_text('{"a":"' + "x" * 200_000)
        with mock.patch.object(t3import, "LONGEST_VALUE", 1000), \
                mock.patch.object(t3import, "CHUNK", 100), open(self.file, "rb") as file:
            with self.assertRaises(BurnglassError) as caught:
                t3import._read(file)
            self.assertEqual(caught.exception.problem.code, "import_too_large")
            self.assertLess(file.tell(), 50_000)

    def test_the_longest_value_is_exact(self):
        with mock.patch.object(t3import, "LONGEST_VALUE", 1000), \
                mock.patch.object(t3import, "CHUNK", 100):
            for length, fits in ((990, True), (1010, False)):
                self.file.write_text(json.dumps("x" * length) + " " * 500)
                with open(self.file, "rb") as file:
                    text = t3import._Json(file)
                    if fits:
                        self.assertEqual(len(text.value()), length)
                    else:
                        self.assertRaises(BurnglassError, text.value)
                    text.detach()

    def test_a_number_goes_on_in_the_next_piece(self):
        self.file.write_text("123,")
        with mock.patch.object(t3import, "CHUNK", 1), open(self.file, "rb") as file:
            text = t3import._Json(file)
            self.assertEqual(text.value(), 123)
            text.detach()


class PrivacyTest(Case):
    def test_reads_only_and_keeps_no_names(self):
        logs = self.home / "claude"
        build(logs)
        Cache().add_logs(logs).write(self.file)
        before = (self.file.read_bytes(), self.file.stat().st_mtime_ns, sorted(os.listdir(self.home)))
        self.assertIn(SECRET.encode(), before[0])
        with mock.patch("sys.stdout.write") as out:
            self.assertEqual(cli.main(["import-t3", "--path", str(self.file)]), 0)
        printed = "".join(call.args[0] for call in out.call_args_list)
        document = json.loads(printed)
        self.assertEqual((document["import"]["days_added"], document["command_problems"]), (4, []))
        kept = b"".join(x.read_bytes() for x in (self.home / "data").rglob("*") if x.is_file())
        for private in (SECRET, str(self.file), "msg_sample", "made-up"):
            self.assertNotIn(private.encode(), kept)
            self.assertNotIn(private, printed)
        self.assertEqual(before, (self.file.read_bytes(), self.file.stat().st_mtime_ns,
                                  sorted(set(os.listdir(self.home)) - {"data"})))

    def test_the_command_shows_left_out_replies_and_failures(self):
        def run(path):
            return cli.run(cli._parser().parse_args(["import-t3", "--path", str(path)]))
        self.cache(reply(AT, 5), reply(0, 5, "b")).write(self.file)
        document = run(self.file)
        self.assertEqual(document["import"], {"days_added": 1, "first_day": DAY, "last_day": DAY})
        self.assertEqual([p["code"] for p in document["command_problems"]], ["bad_date"])
        document = run(self.home / "nothing")
        self.assertIsNone(document["import"])
        self.assertEqual([p["code"] for p in document["command_problems"]], ["import_not_found"])


if __name__ == "__main__":
    unittest.main()
