import os
import time
import unittest
from datetime import datetime, timezone

from tests.support import backend  # noqa: F401
from burnglass.days import add_days, day_range, local_day, plausible


class DaysTest(unittest.TestCase):
    def setUp(self):
        old = os.environ.get("TZ")

        def restore():
            os.environ.pop("TZ") if old is None else os.environ.update(TZ=old)
            time.tzset()
        self.addCleanup(restore)
        # Written as rules, so that the test does not need the time zone files.
        os.environ["TZ"] = "CET-1CEST,M3.5.0,M10.5.0/3"
        time.tzset()

    def test_midnight_around_summer_time(self):
        def day(*parts):
            return local_day(datetime(*parts, tzinfo=timezone.utc).timestamp())
        self.assertEqual(day(2026, 3, 28, 22, 59, 59), "2026-03-28")
        self.assertEqual(day(2026, 3, 28, 23, 0), "2026-03-29")
        self.assertEqual(day(2026, 3, 29, 21, 59, 59), "2026-03-29")
        self.assertEqual(day(2026, 3, 29, 22, 0), "2026-03-30")  # a day of 23 hours
        self.assertEqual(day(2026, 10, 25, 22, 59, 59), "2026-10-25")  # a day of 25 hours

    def test_plausible(self):
        def ok(day):
            return plausible(day, "2027-01-14")
        self.assertEqual([ok("1970-01-01"), ok("2022-12-31"), ok("2023-01-01")], [False, False, True])
        self.assertEqual([ok("2027-01-15"), ok("2027-01-16")], [True, False])

    def test_ranges(self):
        self.assertEqual(add_days("2028-02-28", 1), "2028-02-29")
        self.assertEqual(day_range("2026-12-31", "2027-01-01"), ["2026-12-31", "2027-01-01"])
