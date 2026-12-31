import json
import re
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from tests.support import backend  # noqa: F401
from burnglass import cost, sample
from burnglass.contract import PROMPT_BANDS, Cost, Tokens, prompt_band

DAY = "2027-01-14"
MIXED = Tokens(input=1_000_000, cache_read=10_000_000, cache_write_5m=2_000_000,
               cache_write_1h=500_000, output=300_000)


def usd(model, tokens=Tokens(input=1_000_000), day=DAY, band=0):
    got = cost.cost_of(model, tokens, day, band)
    return got and got.usd


class CalculationTest(unittest.TestCase):
    def test_worked_by_hand(self):
        # Opus 4.1: 1 x 15 + 10 x 1.50 + 2 x 18.75 + 0.5 x 30 + 0.3 x 75 = 105
        # Without a cache: 13.5 x 15 + 0.3 x 75 = 225
        self.assertEqual(cost.cost_of("claude-opus-4-1-20250805", MIXED, DAY, 0), Cost(105.0, 120.0))
        # Opus 5.6: 1 x 4 + 10 x 0.20 + 2 x 5 + 0.5 x 8 + 0.3 x 20 = 26
        # Without a cache: 13.5 x 4 + 0.3 x 20 = 60
        self.assertEqual(cost.cost_of("claude-opus-5-6", MIXED, DAY, 0), Cost(26.0, 34.0))
        # Haiku 5.5: 0.10 + 10 x 0.01 + 2 x 0.125 + 0.5 x 0.20 + 0.3 x 0.50 = 0.70
        # Without a cache: 13.5 x 0.10 + 0.3 x 0.50 = 1.50
        self.assertEqual(cost.cost_of("claude-haiku-5-5", MIXED, DAY, 0), Cost(0.7, 0.8))

    def test_savings_are_negative_when_nothing_was_read_again(self):
        # Sonnet 4.6: a 1-hour write costs 6, plain input 3.
        got = cost.cost_of("claude-sonnet-4-6", Tokens(cache_write_1h=1_000_000), DAY, 0)
        self.assertEqual(got, Cost(6.0, -3.0))

    def test_no_tokens_cost_nothing(self):
        self.assertEqual(cost.cost_of("claude-opus-5", Tokens(), DAY, 0), Cost(0.0, 0.0))

    def test_no_float_drift(self):
        # With floats, 3 x 0.1 gives 0.30000000000000004.
        self.assertEqual(usd("claude-haiku-5-5", Tokens(input=3_000_000)), 0.3)

    def test_a_changed_price_counts_from_its_day(self):
        read = Tokens(cache_read=1_000_000)
        for day, price in (("2026-09-28", 0.2), ("2026-10-06", 0.2), ("2026-10-07", 0.1),
                           (DAY, 0.1), ("2024-01-01", 0.2)):
            self.assertEqual(usd("claude-sonnet-5-5", read, day), price, day)


class BandTest(unittest.TestCase):
    def test_a_prompt_must_be_over_the_limit(self):
        """The pricing page: "up to 100,000" and "over 100,000". The old premium: "> 200K"."""
        for prompt, band in ((0, 0), (99_999, 0), (100_000, 0), (100_001, 100_000),
                             (200_000, 100_000), (200_001, 200_000), (900_000, 200_000)):
            self.assertEqual(prompt_band(Tokens(input=prompt)), band, prompt)

    def test_the_prompt_is_all_input_and_no_output(self):
        self.assertEqual(prompt_band(Tokens(25_000, 25_000, 25_000, 25_000, 500_000)), 0)
        for more in (Tokens(1), Tokens(0, 1), Tokens(0, 0, 1), Tokens(0, 0, 0, 1)):
            self.assertEqual(prompt_band(Tokens(25_000, 25_000, 25_000, 25_000) + more), 100_000)

    def test_worked_by_hand(self):
        # Haiku 5.5 over 100,000: 0.50 + 10 x 0.05 + 2 x 0.625 + 0.5 x 1 + 0.3 x 2.50 = 3.50
        # Without a cache: 13.5 x 0.50 + 0.3 x 2.50 = 7.50
        for band in (100_000, 200_000):
            self.assertEqual(cost.cost_of("claude-haiku-5-5", MIXED, DAY, band), Cost(3.5, 4.0))
        # Sonnet 4 over 200,000: 6 + 10 x 0.60 + 2 x 7.50 + 0.5 x 12 + 0.3 x 22.50 = 39.75
        # Without a cache: 13.5 x 6 + 0.3 x 22.50 = 87.75
        self.assertEqual(cost.cost_of("claude-sonnet-4-20250514", MIXED, "2025-09-01", 200_000),
                         Cost(39.75, 48.0))

    def test_only_where_and_when_a_long_prompt_cost_more(self):
        for model, day, band, price in (
            ("claude-sonnet-4-5", "2026-01-10", 100_000, 3),
            ("claude-sonnet-4-5", "2026-01-10", 200_000, 6),
            ("claude-sonnet-4-5@20250929", "2026-01-10", 200_000, 6),
            ("us.anthropic.claude-sonnet-4-5-20250929-v1:0", "2026-01-10", 200_000, 3),
            ("us.anthropic.claude-haiku-5-5", DAY, 200_000, 0.5),
            ("claude-opus-4-6[1m]", "2026-03-12", 200_000, 10),
            ("claude-opus-4-6[1m]", "2026-03-13", 200_000, 5),
            ("claude-sonnet-4-6", "2026-03-12", 200_000, 6),
            ("claude-sonnet-4-6", "2026-03-13", 200_000, 3),
            ("claude-opus-5-6", DAY, 200_000, 4),
            ("claude-haiku-4-5", DAY, 200_000, 1),
        ):
            self.assertEqual(usd(model, day=day, band=band), price, (model, day, band))


class ModelTest(unittest.TestCase):
    def test_other_names_of_the_same_model(self):
        for model, price in {
            "claude-opus-4-1": 15,
            "claude-opus-4": 15,
            "claude-opus-4-20250514": 15,
            "claude-opus-4-6[1m]": 5,
            "claude-sonnet-4-5@20250929": 3,
            "anthropic.claude-sonnet-4-6": 3,
            "global.anthropic.claude-opus-4-6-v1": 5,
            "us.anthropic.claude-haiku-4-5-20251001-v1:0": 1,
            "us.anthropic.claude-haiku-4-5-20251001-v1:0[1m]": 1,
            "claude-3-5-haiku-20241022": 0.8,
        }.items():
            self.assertEqual(usd(model), price, model)

    def test_a_similar_name_has_no_price(self):
        for model in (
            "claude-opus-4-2", "claude-opus-4-10", "claude-opus-5-7", "claude-opus-6",
            "claude-opus-4-1-20250806", "claude-opus-5-6-20270101", "claude-opus-5-6-fast",
            "claude-opus-5-6-v1", "claude-opus", "claude-haiku-5", "opus", "sonnet[1m]",
            "Claude-Opus-5", "claude-opus-5 ", "claude-opus-5\n", "my-claude-opus-5",
            "other.claude-opus-5", "other/claude-opus-5", "anthropic.claude-opus-9-v1:0",
            "claude-opus-4-1@20250806", "claude-opus-4-1@202508050",
            "claude-opus-5@latest", "", "<synthetic>", sample.UNPRICED,
        ):
            self.assertIsNone(usd(model), model)

    def test_never_raises(self):
        for model, tokens, day in ((None, MIXED, DAY), (["x"], MIXED, DAY), (7, MIXED, DAY),
                                   ("claude-opus-5", None, DAY), ("claude-opus-5", MIXED, None)):
            self.assertIsNone(cost.cost_of(model, tokens, day, 0))


class TableTest(unittest.TestCase):
    def setUp(self):
        self.table = json.loads(cost.TABLE.read_text(encoding="utf-8"))

    def test_date_and_source(self):
        self.assertEqual(cost.price_table(), {
            "date": self.table["date"],
            "source": "https://platform.claude.com/docs/en/about-claude/pricing"})
        date.fromisoformat(self.table["date"])

    def test_shape(self):
        ids = [name for model in self.table["models"] for name in model["ids"]]
        self.assertEqual(len(ids), len(set(ids)))
        for model in self.table["models"]:
            with self.subTest(model["ids"][0]):
                self.assertLessEqual(set(model), {"ids", "source", "prices"})
                self.assertRegex(model.get("source", "https://"), "^https://")
                for name in model["ids"]:
                    self.assertTrue(re.fullmatch(r"claude-[a-z0-9-]+", name), name)
                    self.assertIsNotNone(usd(name))
                starts = [price.pop("from", "") for price in model["prices"]]
                self.assertEqual(starts[0], "")
                self.assertEqual(starts, sorted(set(starts)))
                for start in starts[1:]:
                    date.fromisoformat(start)
                    self.assertLessEqual(start, self.table["date"])
                for price in model["prices"]:
                    if over := price.pop("over", None):
                        self.assertIn(over.pop("prompt"), PROMPT_BANDS)
                        self.assertIs(over.pop("bedrock", False), False)
                        self.assertEqual(set(over), set(cost.TYPES))
                        self.assertTrue(all(over[kind] > price[kind] for kind in cost.TYPES))
                    self.assertEqual(set(price), set(cost.TYPES))
                    self.assertGreater(min(price.values()), 0)

    def test_published_prices(self):
        """Input and output on the pricing page, typed in by hand on 31 December 2026.

        The ratios cannot see a row that belongs to another model. This can.
        """
        page = {
            "claude-fable-5-2": (8, 40), "claude-mythos-5-2": (8, 40),
            "claude-fable-5-1": (10, 50), "claude-mythos-5-1": (10, 50),
            "claude-fable-5": (10, 50), "claude-mythos-5": (10, 50),
            "claude-opus-5-6": (4, 20), "claude-opus-5-5": (4, 20), "claude-opus-5": (5, 25),
            "claude-opus-4-8": (5, 25), "claude-opus-4-7": (5, 25), "claude-opus-4-6": (5, 25),
            "claude-opus-4-5": (5, 25), "claude-opus-4-1": (15, 75), "claude-opus-4": (15, 75),
            "claude-sonnet-5-6": (2, 10), "claude-sonnet-5-5": (2, 10), "claude-sonnet-5": (2, 10),
            "claude-sonnet-4-6": (3, 15), "claude-sonnet-4-5": (3, 15), "claude-sonnet-4": (3, 15),
            "claude-haiku-5-5": (0.1, 0.5), "claude-haiku-4-5": (1, 5),
        }
        ours = {model["ids"][0]: (model["prices"][-1]["input"], model["prices"][-1]["output"])
                for model in self.table["models"] if "source" not in model}
        self.assertEqual(ours, page)

    def test_published_ratios(self):
        """The pricing page's multipliers. Normal output is five times the input on every model."""
        reads = {"claude-fable-5-2": 0.025, "claude-mythos-5-2": 0.025,
                 "claude-fable-5-1": 0.025, "claude-mythos-5-1": 0.025,
                 "claude-opus-5-6": 0.05, "claude-opus-5-5": 0.05,
                 "claude-sonnet-5-6": 0.05, "claude-sonnet-5-5": 0.05}
        for model in self.table["models"]:
            name, price = model["ids"][0], model["prices"][-1]
            if name == "claude-3-haiku-20240307":
                continue  # Anthropic rounded its cache prices: 0.30 and 0.03
            with self.subTest(name):
                for kind, ratio in (("cache_read", reads.get(name, 0.1)), ("cache_write_5m", 1.25),
                                    ("cache_write_1h", 2), ("output", 5)):
                    self.assertAlmostEqual(price[kind], price["input"] * ratio, 9, kind)
                for over in (p["over"] for p in model["prices"] if "over" in p):
                    for kind, ratio in (("cache_read", 0.1), ("cache_write_5m", 1.25),
                                        ("cache_write_1h", 2)):
                        self.assertAlmostEqual(over[kind], over["input"] * ratio, 9, kind)

    def test_a_broken_table_is_reported_and_prices_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "prices.json")
            path.write_text("{", encoding="utf-8")
            self.addCleanup(cost._table.cache_clear)
            self.addCleanup(cost._prices_by_id.cache_clear)
            with mock.patch.object(cost, "TABLE", path):
                cost._table.cache_clear()
                cost._prices_by_id.cache_clear()
                self.assertIsNone(usd("claude-opus-5"))
                with self.assertRaises(ValueError):
                    cost.price_table()


class SampleTest(unittest.TestCase):
    def test_sample_costs_are_worked_out_in_the_same_way(self):
        """Sample prices are invented, so compare the shape: both scale with the input price."""
        real = cost.cost_of(sample.BIG, MIXED, DAY, 0)
        made_up = sample.price_of(sample.BIG, MIXED, DAY, 0)
        self.assertAlmostEqual(made_up.usd / 10, real.usd / 15)
        self.assertAlmostEqual(made_up.cache_savings_usd / 10, real.cache_savings_usd / 15)


if __name__ == "__main__":
    unittest.main()
