import json
import tempfile
import unittest
from pathlib import Path
from zoneinfo import ZoneInfo

from tests.support.log_tree import BIG, SMALL, build


class LogTreeTest(unittest.TestCase):
    """The expected totals below were worked out by hand."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.tree = build(self.root / "one")

    def test_expected_totals_in_amsterdam(self):
        self.assertEqual(self.tree.expected(ZoneInfo("Europe/Amsterdam")), {
            ("2026-03-10", BIG): (120, 14000, 300, 700, 330),
            ("2026-03-11", SMALL): (18, 70, 1200, 0, 7022),
            ("2026-03-28", BIG): (1, 0, 0, 0, 10),
            ("2026-03-29", BIG): (6, 0, 0, 0, 60),
            ("2026-03-30", BIG): (8, 0, 0, 0, 80),
        })

    def test_the_traps_are_there(self):
        lines = [x for f in self.root.rglob("*.jsonl") for x in f.read_text().splitlines() if x]
        good, broken = [], 0
        for line in lines:
            try:
                good.append(json.loads(line))
            except ValueError:
                broken += 1
        self.assertEqual(broken, 2)  # one broken, one unfinished
        output = sum(x["message"].get("usage", {}).get("output_tokens", 0)
                     for x in good if isinstance(x, dict) and x["type"] == "assistant")
        counted = sum(counts[4] for _, _, counts in self.tree.replies)
        self.assertEqual(output - counted, 250 + 80 + 2 * (1 + 40))  # the repeats

    def test_same_bytes_every_time(self):
        build(self.root / "two")
        def read(name):
            top = self.root / name
            return {p.relative_to(top): p.read_bytes() for p in top.rglob("*.jsonl")}
        self.assertEqual(read("one"), read("two"))
