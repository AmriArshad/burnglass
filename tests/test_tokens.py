import json
import os
import tempfile
import time
import tracemalloc
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from tests.support import backend  # noqa: F401
from tests.support.log_tree import BIG, SECRET, SMALL, assistant, build
from burnglass import tokens
from burnglass.contract import BurnglassError, Tokens
from burnglass.days import local_day
from burnglass.store import claude_dir

NOON = datetime(2026, 3, 10, 12, 0, tzinfo=timezone.utc)


def line(number, counts=(1, 2, 3, 4, 5), at=NOON, model=BIG, **usage):
    entry = assistant(at, number, model, counts)
    entry["message"]["usage"].update(usage)
    return entry


def text(*entries):
    return "".join((x if isinstance(x, str) else json.dumps(x)) + "\n" for x in entries)


class Archive:
    """Merges as docs/data.md tells the archive to: the first day stays, the highest values win."""

    def __init__(self):
        self.replies = {}

    def add(self, replies):
        for new in replies:
            day, model, old = self.replies.get(new.key, (new.day, new.model, Tokens()))
            self.replies[new.key] = (day, model, old.highest(new.tokens))

    def daily(self):
        days = {}
        for day, model, count in self.replies.values():
            days[day, model] = days.get((day, model), Tokens()) + count
        return {key: tuple(count.as_dict().values())[:5] for key, count in days.items()}


class Case(unittest.TestCase):
    zone = "UTC0"

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "claude"
        self.project = self.root / "projects" / f"-{SECRET}"
        self.project.mkdir(parents=True)
        self.log = self.project / "a.jsonl"
        old = os.environ.get("TZ")

        def restore():
            os.environ.pop("TZ") if old is None else os.environ.update(TZ=old)
            time.tzset()
        self.addCleanup(restore)
        self.set_zone(self.zone)

    def set_zone(self, rule):
        os.environ["TZ"] = rule
        time.tzset()

    def scan(self, marks=None):
        """As cli.py does it: the marks go through JSON."""
        result = tokens.scan(self.root, json.loads(json.dumps(marks or {})))
        self.assertEqual(len({r.key for r in result.replies}), len(result.replies))
        self.assertNotIn(SECRET, repr(result))
        self.assertNotIn(SECRET, json.dumps(result.marks))
        return result

    def counts(self, result):
        return sorted(tuple(r.tokens.as_dict().values())[:5] for r in result.replies)

    def codes(self, result):
        return [p.code for p in result.problems]

    def total(self, *entries):
        """What a log with only these lines gives, as {(day, model): counts}."""
        self.log.write_text(text(*entries))
        archive = Archive()
        archive.add(self.scan().replies)
        return archive.daily()


class TreeTest(Case):
    def test_the_made_up_folder_in_several_time_zones(self):
        self.root = self.root.parent / "tree"
        tree = build(self.root)
        # As rules, so that the backend does not need the time zone files. The names check them.
        for rule, name in (("CET-1CEST,M3.5.0,M10.5.0/3", "Europe/Amsterdam"),
                           ("EST5EDT,M3.2.0,M11.1.0", "America/New_York"),
                           ("<+1245>-12:45<+1345>,M9.5.0/2:45,M4.1.0/3:45", "Pacific/Chatham")):
            with self.subTest(name):
                self.set_zone(rule)
                archive = Archive()
                result = self.scan()
                archive.add(result.replies)
                self.assertEqual(archive.daily(), tree.expected(ZoneInfo(name)))
                self.assertEqual(result.problems, ())
                self.assertEqual(self.scan(result.marks).replies, ())

    def test_every_way_to_split_the_writing_gives_the_same_total(self):
        self.root = self.root.parent / "tree"
        tree = build(self.root)
        self.set_zone("CET-1CEST,M3.5.0,M10.5.0/3")
        files = {p: p.read_bytes() for p in self.root.rglob("*.jsonl")}
        for step in (97, 1000):  # cuts inside lines, and between the lines of one reply
            with self.subTest(step):
                archive, marks = Archive(), {}
                for path in files:
                    path.write_bytes(b"")
                for end in range(step, max(map(len, files.values())) + step, step):
                    for path, data in files.items():
                        with path.open("ab") as out:
                            out.write(data[end - step:end])
                    result = self.scan(marks)
                    archive.add(result.replies)
                    marks = result.marks
                self.assertEqual(archive.daily(), tree.expected(ZoneInfo("Europe/Amsterdam")))


class DayTest(Case):
    zone = "CET-1CEST,M3.5.0,M10.5.0/3"

    def day(self, *parts):
        (day, _), = self.total(line(1, at=datetime(*parts, tzinfo=timezone.utc)))
        return day

    def test_the_day_of_25_hours(self):
        self.assertEqual(self.day(2026, 10, 24, 21, 59, 59), "2026-10-24")
        self.assertEqual(self.day(2026, 10, 24, 22, 0), "2026-10-25")  # still summer time
        self.assertEqual(self.day(2026, 10, 25, 22, 59, 59), "2026-10-25")  # winter time
        self.assertEqual(self.day(2026, 10, 25, 23, 0), "2026-10-26")

    def test_a_reply_across_midnight_has_one_day(self):
        before = datetime(2026, 3, 10, 22, 59, 59, tzinfo=timezone.utc)
        after = datetime(2026, 3, 10, 23, 0, 1, tzinfo=timezone.utc)
        lines = [line(1, (1, 0, 0, 0, 1), before), line(1, (1, 0, 0, 0, 9), after)]
        expected = {("2026-03-10", BIG): (1, 0, 0, 0, 9)}
        self.assertEqual(self.total(*lines), expected)
        self.assertEqual(self.total(*reversed(lines)), expected)

    def test_forms_of_the_time(self):
        for stamp, day in (("2026-03-10T23:30:00.123Z", "2026-03-11"),
                           ("2026-03-10T23:30:00", "2026-03-11"),  # no zone: UTC, as all others
                           ("2026-03-10T23:30:00+02:00", "2026-03-10")):
            entry = line(1)
            entry["timestamp"] = stamp
            self.assertEqual(list(self.total(entry)), [(day, BIG)], stamp)

    def test_impossible_dates_are_left_out_and_reported(self):
        good = line(1)
        for stamp in ("1970-01-01T00:00:00.000Z", "9999-12-31T23:59:59Z", "0001-01-01T00:00:00Z",
                      "2099-01-01T00:00:00Z", "yesterday", "", None, 5, ["x"]):
            with self.subTest(stamp):
                bad = line(2) | {"timestamp": stamp}
                self.log.write_text(text(bad, good))
                result = self.scan()
                self.assertEqual(len(result.replies), 1)
                self.assertEqual(self.codes(result), ["bad_date"])
                # Still true later, so still said, also after new lines.
                again = self.scan(result.marks)
                self.assertEqual((again.replies, self.codes(again)), ((), ["bad_date"]))
                with self.log.open("a") as out:
                    out.write(text(line(3)))
                self.assertEqual(self.codes(self.scan(again.marks)), ["bad_date"])
        self.assertEqual(self.codes(self.scan()), ["bad_date"])
        no_date = line(2)
        del no_date["timestamp"]
        self.log.write_text(text(no_date))
        self.assertEqual(self.codes(self.scan()), ["bad_date"])


    def test_a_clock_that_was_behind_loses_nothing(self):
        early = line(1, (1, 0, 0, 0, 0), datetime(2026, 3, 1, 12, tzinfo=timezone.utc))
        late = line(2, (2, 0, 0, 0, 0), datetime(2026, 3, 9, 12, tzinfo=timezone.utc))
        later = line(3, (3, 0, 0, 0, 0), datetime(2026, 3, 20, 12, tzinfo=timezone.utc))
        absurd = line(4, (4, 0, 0, 0, 0), datetime(2099, 1, 1, tzinfo=timezone.utc))
        old = line(5, (5, 0, 0, 0, 0), datetime(2020, 1, 1, tzinfo=timezone.utc))

        def on(day, marks):
            with mock.patch.object(tokens, "local_day", side_effect=lambda at: (
                    day if at is clock else local_day(at))), \
                    mock.patch.object(tokens.time, "time", return_value=clock):
                result = self.scan(marks)
            return result, [c[0] for c in self.counts(result)]
        clock = object()
        self.log.write_text(text(early, later, late, absurd, old))
        first, counts = on("1970-01-01", {})  # a flat clock battery
        self.assertEqual((counts, self.codes(first)), ([], ["bad_date"]))
        first, counts = on("2026-03-02", first.marks)
        self.assertEqual((counts, self.codes(first)), ([1], ["bad_date"]))
        # Not yet: new lines are read, and the old ones are not read again.
        with self.log.open("a") as out:
            out.write(text(line(6, (6, 0, 0, 0, 0), datetime(2026, 3, 2, tzinfo=timezone.utc))))
        second, counts = on("2026-03-07", first.marks)
        self.assertEqual(counts, [6])
        third, counts = on("2026-03-08", second.marks)
        self.assertEqual((counts, self.codes(third)), ([1, 2, 6], ["bad_date"]))
        self.assertEqual(on("2026-03-18", third.marks)[1], [])
        fourth, counts = on("2026-03-30", third.marks)
        self.assertEqual((counts, self.codes(fourth)), ([1, 2, 3, 6], ["bad_date"]))
        # What is left has a date that is really wrong. It does not cost a full read each time.
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            self.assertEqual(on("2027-01-14", fourth.marks)[1], [])

        self.log.write_text(text(early, late))
        first, _ = on("2026-03-02", {})
        second, counts = on("2026-03-09", first.marks)
        self.assertEqual((counts, second.problems), ([1, 2], ()))


class LineTest(Case):
    def only(self, *entries):
        """The counts of the only model on the only day."""
        (counts,) = self.total(*entries).values()
        return counts

    def test_the_highest_of_each_field(self):
        self.assertEqual(self.only(line(1, (9, 1, 5, 1, 1)), line(1, (1, 8, 1, 7, 6)),
                                   line(1, (0, 0, 0, 0, 0))), (9, 8, 5, 7, 6))

    def test_what_makes_a_reply(self):
        same_message = line(1) | {"requestId": "req_other"}
        self.assertEqual(self.only(line(1), same_message), (2, 4, 6, 8, 10))
        same_request = line(2) | {"requestId": line(1)["requestId"]}
        self.assertEqual(self.only(line(1), same_request), (2, 4, 6, 8, 10))
        no_request = line(1)
        del no_request["requestId"]
        self.assertEqual(self.only(no_request, no_request), (1, 2, 3, 4, 5))

    def test_the_key_is_the_same_everywhere(self):
        self.log.write_text(text(line(1)))
        first = self.scan().replies[0].key
        self.log.rename(self.project / "b.jsonl")
        self.assertEqual(self.scan().replies[0].key, first)
        self.assertNotIn("sample", first)

    def test_without_any_id_only_a_copy_is_the_same(self):
        entries = []
        for uuid in ("u1", "u1", "u2", None, None):
            entry = line(1) | {"uuid": uuid}
            del entry["requestId"], entry["message"]["id"]
            entries.append(entry)
        self.assertEqual(self.only(*entries), (3, 6, 9, 12, 15))

    def test_cache_writes(self):
        def writes(**usage):
            return self.only(line(1, (1, 0, 0, 0, 0), **usage))[2:4]
        self.assertEqual(writes(cache_creation_input_tokens=70, cache_creation=None), (70, 0))
        self.assertEqual(writes(cache_creation_input_tokens=70, cache_creation={
            "ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 60}), (10, 60))
        # A new kind that we do not know must not get lost.
        self.assertEqual(writes(cache_creation_input_tokens=70, cache_creation={
            "ephemeral_1h_input_tokens": 60, "new": 10}), (10, 60))
        self.assertEqual(writes(cache_creation_input_tokens=0, cache_creation={
            "ephemeral_5m_input_tokens": 10, "ephemeral_1h_input_tokens": 60}), (10, 60))

    def test_values_that_are_not_counts(self):
        for wrong in (-5, "7", None, True, [1], {"a": 1}, float("nan"), float("inf"), 10**30):
            with self.subTest(wrong):
                self.log.write_text(text(line(1, (0, 2, 0, 0, 0), input_tokens=wrong)))
                self.assertEqual(self.counts(self.scan()), [(0, 2, 0, 0, 0)])
        self.assertEqual(self.only(line(1, (0, 2, 0, 0, 0), input_tokens=7.0))[0], 7)

    def test_unknown_fields_change_nothing(self):
        self.assertEqual(self.only(line(1, new_tokens=99, output_tokens_details={
            "thinking_tokens": 4}) | {"new": {"usage": {"input_tokens": 5}}}), (1, 2, 3, 4, 5))

    def test_lines_that_are_no_reply(self):
        def but(**changes):
            entry = line(1)
            entry["message"].update(changes)
            return entry
        # What a subagent used is repeated in the result that the main session gets.
        result = {"type": "user", "timestamp": "2026-03-10T10:00:00Z", "role": "assistant",
                  "toolUseResult": {"totalTokens": 9, "usage": {"input_tokens": 9}},
                  "message": line(1)["message"]}
        self.assertEqual(self.total(
            result, but(model="<synthetic>"), but(model=None), but(model=""), but(model="a\ud800"),
            but(model=7), but(usage=None), but(usage=[1]), but(usage={}), line(2, (0, 0, 0, 0, 0)),
            line(1) | {"message": "text"}, "null", '"assistant" "usage"', '["assistant", "usage"]',
            '{"type": "assistant", "usage": ' + "[" * 200_000,
            '{"type": "assistant", "usage": ' + "9" * 5000 + "}"), {})
        self.assertEqual(self.codes(self.scan()), [])

    def test_ids_with_broken_text(self):
        entry = line(1)
        entry["message"]["id"] = "\ud800"
        self.assertEqual(self.only(entry), (1, 2, 3, 4, 5))

    def test_bytes_that_are_not_text(self):
        self.log.write_bytes(b'{"type": "assistant", "usage": "\xff\xfe"}\n\x00\x00\n'
                             + text(line(1)).replace("\n", "\r\n").encode())
        self.assertEqual(self.counts(self.scan()), [(1, 2, 3, 4, 5)])


class IterationsTest(Case):
    """Tokens that `usage` leaves out and only `usage.iterations` has."""

    def step(self, kind, output, **more):
        return {"type": kind, "input_tokens": 10, "cache_creation_input_tokens": 3,
                "output_tokens": output} | more

    def models(self, *entries):
        return {model: counts for (_, model), counts in self.total(*entries).items()}

    def test_an_ordinary_reply_counts_once(self):
        steps = [self.step("message", 2), self.step("message", 3, model=BIG),
                 self.step("message", 3, model="another name for it")]
        self.assertEqual(self.models(line(1, iterations=steps)), {BIG: (1, 2, 3, 4, 5)})
        for odd in (None, 5, [None, 5, {}], [{"type": ["x"]}], [{"type": "new", "input_tokens": 9}]):
            self.assertEqual(self.models(line(1, iterations=odd)), {BIG: (1, 2, 3, 4, 5)})

    def test_an_advisor_is_its_own_model(self):
        steps = [self.step("advisor_message", 100, model=SMALL),
                 self.step("advisor_message", 200, model=SMALL),
                 self.step("advisor_message", 200, model="<synthetic>")]
        # The first line of the reply is from before the advisor was done.
        self.assertEqual(self.models(line(1), line(1, iterations=steps[:1]), line(1, iterations=steps)),
                         {BIG: (1, 2, 3, 4, 5), SMALL: (20, 0, 6, 0, 300)})

    def test_an_advisor_of_the_same_model(self):
        self.log.write_text(text(line(1, iterations=[self.step("advisor_message", 100, model=BIG)])))
        self.assertEqual(self.counts(self.scan()), [(1, 2, 3, 4, 5), (10, 0, 3, 0, 100)])

    def test_a_summary_inside_the_reply(self):
        self.assertEqual(self.models(line(1, iterations=[self.step("compaction", 50)])),
                         {BIG: (11, 2, 6, 4, 55)})

    def test_a_reply_that_another_model_took_over(self):
        steps = [self.step("message", 40, model="first"), self.step("message", 0, model="second"),
                 self.step("message", 2, model=SMALL),  # a server tool gives a model two steps
                 self.step("fallback_message", 5, model=SMALL)]
        expected = {SMALL: (1, 2, 3, 4, 5), "first": (10, 0, 3, 0, 40)}
        self.assertEqual(self.models(line(1, model=SMALL, iterations=steps)), expected)
        # In a stream, the first lines name the first model and have a part of its tokens.
        early, last = line(1, (10, 0, 3, 0, 7), model="first"), line(1, model="first", iterations=steps)
        self.assertEqual(self.models(early, last), expected)
        self.assertEqual(self.models(last, early), expected)


class FileTest(Case):
    def test_only_new_lines_are_read(self):
        self.log.write_text(text(line(1)))
        first = self.scan()
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            same = self.scan(first.marks)  # an unchanged file is not even opened
        self.assertEqual((same.replies, same.marks), ((), first.marks))
        with self.log.open("a") as out:
            out.write(text(line(2, (7, 0, 0, 0, 0))))
        with mock.patch.object(tokens.json, "loads", wraps=json.loads) as loads:
            second = tokens.scan(self.root, first.marks)
        self.assertEqual(loads.call_count, 1)
        self.assertEqual(self.counts(second), [(7, 0, 0, 0, 0)])

    def test_later_lines_of_a_reply_bring_it_back(self):
        self.log.write_text(text(line(1, (5, 50, 0, 0, 1))))
        first = self.scan()
        with self.log.open("a") as out:
            out.write(text(line(1, (5, 50, 0, 0, 90))))
        second = self.scan(first.marks)
        self.assertEqual([r.key for r in second.replies], [r.key for r in first.replies])
        self.assertEqual(self.counts(second), [(5, 50, 0, 0, 90)])

    def test_a_line_in_two_pieces(self):
        whole = text(line(1, model="modèle"), line(2, (7, 0, 0, 0, 0), model="modèle"))
        whole = whole.replace("\\u00e8", "è").encode()
        for cut in (len(whole) // 2 + 20, whole.rindex(b"\xc3") + 1, len(whole) - 2):
            self.log.write_bytes(whole[:cut])
            first = self.scan()
            self.assertEqual(self.counts(first), [(1, 2, 3, 4, 5)])
            self.log.write_bytes(whole)
            self.assertEqual(self.counts(self.scan(first.marks)), [(7, 0, 0, 0, 0)])

    def test_a_complete_last_line_without_a_line_break(self):
        whole = text(line(1))
        self.log.write_text(whole[:-1])
        first = self.scan()
        self.assertEqual(self.counts(first), [(1, 2, 3, 4, 5)])
        self.assertEqual(self.scan(first.marks).replies, ())
        self.log.write_text(whole + text(line(2)))
        self.assertEqual(len(self.scan(first.marks).replies), 2)  # the first one again: harmless

    def test_a_file_that_shrinks_or_changes_is_read_again(self):
        self.log.write_text(text(line(1), line(2)))
        marks = self.scan().marks
        for name, new, count in (("shorter", text(line(3)), 1),
                                 ("same size", text(line(4), line(5)), 2),
                                 ("longer", text(line(6), line(7), line(8)), 3)):
            with self.subTest(name):
                self.log.write_text(new)
                os.utime(self.log, ns=(1, 1))
                self.assertEqual(len(self.scan(marks).replies), count)
        other = self.project / "other"
        other.write_text(text(line(9), line(10), line(11)))
        other.replace(self.log)
        self.assertEqual(len(self.scan(marks).replies), 3)

    def test_a_deleted_file(self):
        self.log.write_text(text(line(1)))
        marks = self.scan().marks
        self.assertEqual(len(marks["files"]), 1)
        self.log.unlink()
        result = self.scan(marks)
        self.assertEqual((result.replies, result.marks["files"], result.problems), ((), {}, ()))

    def test_deleted_while_we_look(self):
        self.log.write_text(text(line(1)))
        with mock.patch.object(tokens, "_read", side_effect=FileNotFoundError):
            self.assertEqual(self.scan().problems, ())

    def test_an_unreadable_file_leaves_the_rest_and_its_mark(self):
        self.log.write_text(text(line(1)))
        (self.project / "b.jsonl").write_text(text(line(2, (7, 0, 0, 0, 0))))
        first = self.scan()
        with self.log.open("a") as out:
            out.write(text(line(3)))
        (self.project / "c.jsonl").write_text(text(line(4, (8, 0, 0, 0, 0))))
        real = open

        def refuse(path, *args, **kwargs):  # the tests may run as root, whom no mode stops
            if Path(path) == self.log:
                raise PermissionError(13, "no", str(path))
            return real(path, *args, **kwargs)
        with mock.patch("builtins.open", side_effect=refuse):
            result = self.scan(first.marks)
        self.assertEqual(self.codes(result), ["log_unreadable"])
        self.assertEqual(self.counts(result), [(8, 0, 0, 0, 0)])
        later = self.scan(result.marks)
        self.assertEqual((self.counts(later), later.problems), ([(1, 2, 3, 4, 5)], ()))

    def refuse_folder(self, folder):
        real = os.scandir

        def scandir(path):
            if Path(path) == folder:
                raise PermissionError(13, "no", str(path))
            return real(path)
        return mock.patch.object(tokens.os, "scandir", side_effect=scandir)

    def test_an_unreadable_folder_keeps_its_marks(self):
        self.log.write_text(text(line(1)))
        (self.root / "projects" / "b.jsonl").write_text(text(line(2)))
        first = self.scan()
        with self.refuse_folder(self.project):
            result = self.scan(first.marks)
        self.assertEqual((self.codes(result), result.marks), (["log_unreadable"], first.marks))

    def test_nothing_readable_is_a_failure_not_an_empty_history(self):
        with self.refuse_folder(self.root / "projects"), self.assertRaises(BurnglassError) as caught:
            tokens.scan(self.root, {})
        self.assertEqual(caught.exception.problem.code, "log_unreadable")

    def test_no_folder_at_all_is_an_empty_history(self):
        self.root = self.root / "missing"
        result = self.scan()
        self.assertEqual((result.replies, result.problems), ((), ()))

    def test_deep_folders_links_and_pipes(self):
        deep = self.project / "s" / "subagents" / "workflows" / "w"
        deep.mkdir(parents=True)
        (deep / "agent-1.jsonl").write_text(text(line(1)))
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        (elsewhere / "x.jsonl").write_text(text(line(2)))
        (elsewhere / "notes.txt").write_text(text(line(3)))
        (self.project / "link").symlink_to(elsewhere)
        (elsewhere / "circle").symlink_to(self.project)
        (self.project / "broken.jsonl").symlink_to(self.root / "nowhere")
        os.mkfifo(self.project / "pipe.jsonl")
        result = self.scan()
        self.assertEqual((len(result.replies), result.problems), (2, ()))

    def test_marks_that_make_no_sense_mean_read_everything(self):
        self.log.write_text(text(line(1)))
        good = self.scan().marks
        (name, mark), = good["files"].items()
        for marks in ({"version": 99, "files": good["files"]}, {"version": 1}, {"files": 5},
                      {"version": 1, "files": {name: None}}, {"version": 1, "files": {name: [1]}},
                      {"version": 1, "files": {name: [-5, 0, 0, "", ""]}},
                      {"version": 1, "files": {name: [10**9, 0, 0, mark[3], ""]}}):
            with self.subTest(marks):
                self.assertEqual(len(self.scan(marks).replies), 1)

    def test_marks_do_not_name_the_file(self):
        name = "f1d2d2f9-0000-4000-8000-000000000001"
        (self.project / f"{name}.jsonl").write_text(text(line(1)))
        saved = json.dumps(self.scan().marks)
        for private in (name, SECRET, "projects", str(self.root)):
            self.assertNotIn(private, saved)


class SizeTest(Case):
    def test_long_lines_are_read_and_endless_ones_skipped(self):
        with mock.patch.object(tokens, "LONGEST_LINE", 20_000), mock.patch.object(tokens, "BUFFER", 512):
            readable, endless = line(1), line(2)
            readable["message"]["content"] = "x" * 15_000
            endless["message"]["content"] = "x" * 50_000
            self.log.write_text(text(readable, endless, line(3, (7, 0, 0, 0, 0)))
                                + json.dumps(endless)[:-1])
            first = self.scan()
            self.assertEqual(self.counts(first), [(1, 2, 3, 4, 5), (7, 0, 0, 0, 0)])
            with self.log.open("a") as out:
                out.write("}\n" + text(line(4, (8, 0, 0, 0, 0))))
            self.assertEqual(self.counts(self.scan(first.marks)), [(8, 0, 0, 0, 0)])

    def test_memory_does_not_grow_with_the_file(self):
        with self.log.open("w") as out:
            for number in range(20):
                out.write(json.dumps({"type": "user", "message": "x" * (1 << 20)}) + "\n")
                out.write(text(line(number)))
            out.write("x" * (60 << 20) + "\n")  # one line longer than the longest allowed
        with mock.patch.object(tokens, "LONGEST_LINE", 2 << 20):
            tracemalloc.start()
            self.addCleanup(tracemalloc.stop)
            self.assertEqual(len(self.scan().replies), 20)
        self.assertLess(tracemalloc.get_traced_memory()[1], 10 << 20)


class FolderTest(unittest.TestCase):
    def test_the_setting_names_one_folder(self):
        # Claude Code 2.1.358 takes commas and colons as part of the name.
        for value in ("/made-up/a", "/made-up/a,/made-up/b", "/made-up/a:/made-up/b"):
            with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": value}):
                self.assertEqual(claude_dir(), Path(value))
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": "", "HOME": "/made-up"}):
            self.assertEqual(claude_dir(), Path("/made-up/.claude"))


if __name__ == "__main__":
    unittest.main()
