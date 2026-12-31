import unittest

from tests.support import backend  # noqa: F401
from burnglass import document as doc
from burnglass.contract import Cost, DayUsage, LimitState, Meter, Tokens
from burnglass.models import undated_id

TODAY = "2027-01-14"


def price_of(model, tokens, day, band):
    return Cost(tokens.total / 100 * (2 if band else 1), 1.0) if model != "claude-sample-9" else None


def row(day, model="claude-opus-4-1", output=100, band=0):
    return DayUsage(day, model, Tokens(1, 2, 3, 4, output - 10), 2, band)


class TokensTest(unittest.TestCase):
    def test_total_and_sum(self):
        self.assertEqual((Tokens(1, 2, 3, 4, 5) + Tokens(10, 20, 30, 40, 50)).as_dict(), {
            "input": 11, "cache_read": 22, "cache_write_5m": 33, "cache_write_1h": 44,
            "output": 55, "total": 165})

    def test_highest_is_per_field(self):
        self.assertEqual(Tokens(9, 0, 3, 0, 1).highest(Tokens(1, 5, 0, 0, 7)), Tokens(9, 5, 3, 0, 7))


class TotalsTest(unittest.TestCase):
    def test_all_priced(self):
        got = doc.totals([row(TODAY), row(TODAY, output=50)], price_of)
        self.assertEqual(got["replies"], 4)
        self.assertEqual(got["cost"], {
            "usd": 1.5, "cache_savings_usd": 2.0, "partial": False, "unpriced_tokens": 0})

    def test_some_without_a_price(self):
        got = doc.totals([row(TODAY), row(TODAY, "claude-sample-9", 70)], price_of)
        self.assertEqual(got["cost"], {
            "usd": 1.0, "cache_savings_usd": 1.0, "partial": True, "unpriced_tokens": 70})

    def test_no_price_at_all_is_null_and_not_zero(self):
        got = doc.totals([row(TODAY, "claude-sample-9", 70)], price_of)["cost"]
        self.assertIsNone(got["usd"])
        self.assertTrue(got["partial"])

    def test_nothing_costs_zero(self):
        self.assertEqual(doc.totals([], price_of)["cost"]["usd"], 0)

    def test_bands_have_their_own_price_and_one_sum(self):
        entry, = doc.by_model([row(TODAY), row(TODAY, output=50, band=100_000)], price_of)
        self.assertEqual((entry["tokens"]["total"], entry["replies"]), (150, 4))
        self.assertEqual(entry["cost"]["usd"], 2.0)  # 1.00 + 2 x 0.50

    def test_ids_of_one_model_are_one_row(self):
        dated = "claude-haiku-4-5-20251001"
        ids = [dated, "claude-haiku-4-5", dated + "[1m]", "claude-haiku-4-5@20251001",
               f"us.anthropic.{dated}-v1:0", f"anthropic.{dated}-v1:0[1m]"]
        seen = []

        def price(model, tokens, day, band):
            seen.append(model)
            return price_of(model, tokens, day, band)
        entries = doc.by_model([row(TODAY, i) for i in ids] + [row(TODAY, "claude-haiku-5")], price)
        self.assertEqual([(e["model"], e["name"], e["tokens"]["total"]) for e in entries],
                         [("claude-haiku-4-5", "Haiku 4.5", 600), ("claude-haiku-5", "Haiku 5", 100)])
        self.assertEqual(seen[:6], ids)  # the price can depend on the platform and the date

    def test_only_a_date_at_the_end_is_dropped(self):
        for model in ("claude-opus-4-5-20251101-fast", "claude-opus-4-5-2025110", "other-20251101"):
            self.assertEqual(undated_id(model), model)

    def test_models_with_most_tokens_first(self):
        rows = [row(TODAY, "b", 20), row(TODAY, "a", 90), row("2027-01-13", "b", 80)]
        got = [(m["model"], m["tokens"]["total"]) for m in doc.by_model(rows, price_of)]
        self.assertEqual(got, [("b", 100), ("a", 90)])


class HistoryTest(unittest.TestCase):
    def test_period_edges(self):
        # 30 days with today end on 16 December. The day before is outside.
        rows = [row("2026-12-15", output=1000), row("2026-12-16", output=200), row(TODAY)]
        periods = doc.history(rows, TODAY, price_of, None)["periods"]
        self.assertEqual(periods["30d"]["from"], "2026-12-16")
        self.assertEqual(periods["30d"]["tokens"]["total"], 300)
        self.assertEqual(periods["90d"]["tokens"]["total"], 1300)
        self.assertEqual(periods["365d"]["from"], "2026-01-15")
        self.assertEqual(periods["all"]["from"], "2026-12-15")

    def test_days_have_no_gaps(self):
        days = doc.history([row("2027-01-11"), row("2027-01-13")], TODAY, price_of, None)["days"]
        self.assertEqual([(d["day"][-2:], d["tokens"]["total"]) for d in days],
                         [("11", 100), ("12", 0), ("13", 100), ("14", 0)])
        self.assertEqual(days[1]["models"], [])

    def test_empty(self):
        got = doc.history([], TODAY, price_of, None)
        self.assertEqual((got["first_day"], got["days"]), (None, []))
        self.assertEqual(got["periods"]["all"]["tokens"]["total"], 0)

    def test_a_model_with_and_without_a_date_is_one_row_everywhere(self):
        rows = [row(TODAY, "claude-opus-4-5"), row(TODAY, "claude-opus-4-5-20251101")]
        got = doc.history(rows, TODAY, price_of, None)
        for part in (got["periods"]["30d"], got["days"][-1]):
            self.assertEqual([(m["model"], m["tokens"]["total"]) for m in part["models"]],
                             [("claude-opus-4-5", 200)])

    def test_not_known_is_null(self):
        self.assertIsNone(doc.history(None, TODAY, price_of, None))

    def test_rows_after_today_stay_visible(self):
        got = doc.history([row("2027-01-16")], TODAY, price_of, None)
        self.assertEqual(got["periods"]["30d"]["tokens"]["total"], 100)
        self.assertEqual(got["days"][-1]["day"], "2027-01-16")


class LimitsTest(unittest.TestCase):
    def level(self, percent, severity="normal"):
        return doc.meter_level(Meter("session", percent, None, severity=severity))

    def test_levels(self):
        self.assertEqual([self.level(p) for p in (0, 79.9, 80, 99.9, 100, 104)],
                         ["normal", "normal", "near", "near", "reached", "reached"])
        self.assertEqual(self.level(10, "warning"), "near")
        self.assertEqual(self.level(10, "something new"), "normal")

    def test_labels(self):
        def label(kind, scope=None):
            return doc.meter_label(Meter(kind, 1, None, scope=scope))
        self.assertEqual(label("session"), "5-hour limit")
        self.assertEqual(label("weekly_all"), "Weekly limit")
        self.assertEqual(label("weekly_scoped", "Opus"), "Weekly limit, Opus")
        self.assertEqual(label("new_kind"), "Other limit")

    def test_model_names(self):
        for model, name in {
            "claude-opus-4-1-20250805": "Opus 4.1",
            "claude-3-5-sonnet-20241022": "Sonnet 3.5",
            "claude-haiku-5": "Haiku 5",
            "other-model": "other-model",
            "claude-opus-5[1m]": "Opus 5",
            "claude-opus-4-5@20251101": "Opus 4.5",
            "global.anthropic.claude-opus-4-6-v1": "Opus 4.6",
            "us.anthropic.claude-haiku-4-5-20251001-v1:0": "Haiku 4.5",
            "vendor/claude-opus-5": "vendor/claude-opus-5",
        }.items():
            self.assertEqual(doc.model_name(model), name)


class DocumentTest(unittest.TestCase):
    def build(self, state, rows=(), **more):
        return doc.document(command="snapshot", now=1000, today=TODAY, interval=300, state=state,
                            rows=rows, price_of=price_of, **more)

    def test_setup(self):
        some = [row(TODAY)]
        for state, rows, setup in (
            (LimitState(), None, "first_run"),
            (LimitState(), [], "first_run"),
            (LimitState(), some, "ready"),
            (LimitState(read_at=5), None, "ready"),
            (LimitState(installed=False), some, "claude_missing"),
            (LimitState(installed=True, signed_in=False, read_at=5), some, "signed_out"),
        ):
            self.assertEqual(self.build(state, rows)["setup"], setup)
        self.assertEqual(self.build(LimitState(), None, unreadable=True)["setup"], "ready")

    def test_usage_today(self):
        self.assertIsNone(self.build(LimitState(), None)["usage_today"])
        self.assertEqual(self.build(LimitState(), [])["usage_today"]["tokens"]["total"], 0)
        got = self.build(LimitState(), [row("2027-01-13", output=70), row(TODAY)])["usage_today"]
        self.assertEqual((got["tokens"]["total"], len(got["models"])), (100, 1))

    def test_limit_state_passes_through(self):
        got = self.build(LimitState(plan="max", status="failed", read_at=900, next_try_at=1300))
        self.assertEqual(got["limits"]["next_try_at"], 1300)
        self.assertEqual((got["limits"]["status"], got["claude"]["plan"]), ("failed", "max"))

    def test_stale_at(self):
        self.assertEqual(self.build(LimitState(read_at=100))["limits"]["stale_at"], 1000)
        self.assertIsNone(self.build(LimitState())["limits"]["stale_at"])
        # Read in the future: the clock was set back, so the age is not known.
        self.assertEqual(self.build(LimitState(read_at=9000))["limits"]["stale_at"], 1000)
