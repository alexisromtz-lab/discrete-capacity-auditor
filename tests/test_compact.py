"""The compaction bound is measured inside a day, and it is never negative.

Two properties carry the whole palanca:

* ``compact_revenue`` never loses money: filling the day as one contiguous block
  can only help a monotone knapsack.
* ``compact_minutes`` never loses minutes, and it is *not* the global bound. The
  discriminating case is two short free gaps on different days: nothing can be
  compacted inside either day, while merging them invents capacity that cannot be
  sold because Monday's free minutes do not occur on Tuesday.
"""

import random
import unittest

from discrete_capacity import InvalidInput, compact_minutes, compact_revenue
from discrete_capacity.day import recoverable_minutes

CATALOG = (60, 75, 120)
PRICES = ((60, 600), (75, 750), (120, 1200))


class CompactionTest(unittest.TestCase):
    def test_one_declared_day_is_the_old_bound(self):
        gaps = (50, 35, 20, 110, 25, 45, 70, 15)
        self.assertEqual(compact_minutes(CATALOG, (gaps,)), recoverable_minutes(CATALOG, gaps))

    def test_days_are_never_merged(self):
        days = ((50,), (110,))
        self.assertEqual(compact_minutes(CATALOG, days), 0)
        merged = recoverable_minutes(CATALOG, (50, 110))
        self.assertEqual(merged, 75)
        self.assertGreater(merged, compact_minutes(CATALOG, days))

    def test_compacting_never_loses_money_and_the_merge_would(self):
        days = ((50,), (110,))
        as_it_stands, compacted = compact_revenue(PRICES, days)
        self.assertEqual(as_it_stands, 750)
        self.assertEqual(compacted, 750)
        merged_before, merged_after = compact_revenue(PRICES, ((50, 110),))
        self.assertEqual(merged_before, 750)
        self.assertEqual(merged_after, 1500, "one day of 160 min buys two 75s")
        self.assertEqual(compact_minutes(CATALOG, days), 0)

    def test_invariants_over_two_hundred_random_agendas(self):
        rng = random.Random(20261129)
        for _ in range(200):
            days = tuple(
                tuple(rng.randint(0, 240) for _ in range(rng.randint(1, 5)))
                for _ in range(rng.randint(1, 3))
            )
            with self.subTest(days=days):
                self.assertGreaterEqual(compact_minutes(CATALOG, days), 0)
                as_it_stands, compacted = compact_revenue(PRICES, days)
                self.assertGreaterEqual(compacted, as_it_stands)
                per_day = sum(recoverable_minutes(CATALOG, day) for day in days)
                self.assertEqual(compact_minutes(CATALOG, days), per_day)

    def test_empty_agenda_is_rejected(self):
        with self.assertRaises(InvalidInput):
            compact_minutes(CATALOG, ())
        with self.assertRaises(InvalidInput):
            compact_minutes(CATALOG, ((),))


if __name__ == "__main__":
    unittest.main()
