import random
import unittest

from discrete_capacity.day import (
    actual_residue,
    day_report,
    recoverable_minutes,
    structural_floor,
)

STUDIO = (60, 75, 120)
COLLAPSED = (15, 60, 75, 120)
# Declared benchmark day: eight fragmented gaps, 370 free minutes. Synthetic by
# construction -- it is a fixture, not an observation of anybody's agenda.
BENCHMARK = (50, 35, 20, 110, 25, 45, 70, 15)


class DayTest(unittest.TestCase):
    def test_benchmark_day_under_the_real_catalog(self):
        self.assertEqual(sum(BENCHMARK), 370)
        self.assertEqual(actual_residue(STUDIO, BENCHMARK), 235)
        self.assertEqual(structural_floor(STUDIO, BENCHMARK), 10)
        self.assertEqual(recoverable_minutes(STUDIO, BENCHMARK), 225)
        self.assertEqual(370 - actual_residue(STUDIO, BENCHMARK), 135)

    def test_benchmark_day_after_collapsing_the_catalog(self):
        self.assertEqual(actual_residue(COLLAPSED, BENCHMARK), 40)
        self.assertEqual(structural_floor(COLLAPSED, BENCHMARK), 10)
        self.assertEqual(recoverable_minutes(COLLAPSED, BENCHMARK), 30)
        self.assertEqual(370 - actual_residue(COLLAPSED, BENCHMARK), 330)

    def test_recoverable_is_never_negative(self):
        rng = random.Random(7)
        for _ in range(50):
            gaps = tuple(rng.randint(0, 180) for _ in range(rng.randint(1, 6)))
            self.assertGreaterEqual(recoverable_minutes(STUDIO, gaps), 0, gaps)

    def test_recoverable_is_zero_when_the_day_is_one_gap(self):
        self.assertEqual(recoverable_minutes(STUDIO, (110,)), 0)

    def test_report_separates_capacity_from_revenue(self):
        report = day_report(STUDIO, BENCHMARK)
        self.assertEqual(report["free_minutes"], 370)
        self.assertEqual(report["usable_minutes"], 135)
        self.assertEqual(report["dead_gap_lengths_below_minimum"], 45)
        self.assertNotIn("revenue_max", report)

        with_prices = day_report(STUDIO, BENCHMARK, [(60, 600), (75, 750), (120, 1200)])
        self.assertEqual(with_prices["revenue_max"], 3600)
        self.assertEqual(with_prices["usable_minutes"], 135)

    def test_empty_day_is_rejected(self):
        with self.assertRaises(Exception):
            actual_residue(STUDIO, ())


if __name__ == "__main__":
    unittest.main()
