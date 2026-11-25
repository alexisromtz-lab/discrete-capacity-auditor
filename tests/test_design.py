import unittest

from discrete_capacity.design import (
    collapse_duration,
    dominates,
    measure,
    rank,
    sweep,
    verify_collapse,
)
from discrete_capacity.semigroup import InvalidInput, shape

STUDIO = (60, 75, 120)
BENCHMARK = (50, 35, 20, 110, 25, 45, 70, 15)


class CollapseTest(unittest.TestCase):
    def test_collapse_duration_is_the_gcd(self):
        self.assertEqual(collapse_duration(STUDIO), 15)
        self.assertEqual(collapse_duration((30, 45)), 15)
        self.assertEqual(collapse_duration((30, 40)), 10)

    def test_collapse_theorem_holds_over_the_whole_day(self):
        info = verify_collapse(STUDIO, 1440)
        self.assertTrue(info.collapsed)
        self.assertEqual(info.conductor_minutes, 0)

    def test_collapse_theorem_on_a_coprime_catalog(self):
        info = verify_collapse((30, 45), 600)
        self.assertEqual(info.gcd, 15)


class DominationTest(unittest.TestCase):
    def test_adding_the_gcd_beats_adding_twenty(self):
        better = measure(STUDIO, BENCHMARK, 15)
        worse = measure(STUDIO, BENCHMARK, 20)
        self.assertEqual(better.usable_minutes, 330)
        self.assertEqual(worse.usable_minutes, 300)
        self.assertEqual(better.dead_lengths, 0)
        self.assertEqual(worse.dead_lengths, 5)
        self.assertEqual(better.residue_ceiling, 14)
        self.assertEqual(worse.residue_ceiling, 19)
        self.assertTrue(dominates(better, worse))
        self.assertFalse(dominates(worse, better))

    def test_lowering_the_gcd_does_not_lower_the_achieved_residue(self):
        plus20 = measure(STUDIO, BENCHMARK, 20)
        self.assertEqual(plus20.gcd_after, 5)
        self.assertGreater(plus20.residue_ceiling, 14)

    def test_architecture_of_the_four_candidates(self):
        measured = {c.duration: c for c in sweep(STUDIO, BENCHMARK, [15, 20, 30, 45])}
        self.assertEqual({d: c.usable_minutes for d, c in measured.items()},
                         {15: 330, 20: 300, 30: 255, 45: 255})
        self.assertEqual({d: c.dead_lengths for d, c in measured.items()},
                         {15: 0, 20: 5, 30: 15, 45: 30})
        self.assertEqual(rank(measured.values())[0].duration, 15)

    def test_adding_an_existing_duration_is_rejected(self):
        with self.assertRaises(InvalidInput):
            measure(STUDIO, BENCHMARK, 60)

    def test_float_candidate_is_rejected(self):
        with self.assertRaises(InvalidInput):
            measure(STUDIO, BENCHMARK, 15.0)

    def test_collapsed_catalog_has_zero_structural_dead_zone(self):
        info = shape((15, 60, 75, 120))
        self.assertEqual(info.minimum_block, 15)
        self.assertTrue(info.collapsed)


if __name__ == "__main__":
    unittest.main()
