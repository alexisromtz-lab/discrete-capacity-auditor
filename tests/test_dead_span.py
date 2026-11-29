"""The dead count is settled by the shortest service; the mass is not.

``dead_gaps`` enumerates, ``dead_span`` computes a closed form. Tying them over
random catalogs and random windows is what makes the identity a measurement
rather than a claim, and the second test is the one that carries the point: two
menus with the same shortest service have the same dead count and different
unsellable minutes.
"""

import random
import unittest

from discrete_capacity.semigroup import (
    InvalidInput,
    catalog_key,
    dead_gaps,
    dead_span,
    phantom_mass,
)


def brute_mass(catalog, low, high):
    """Coin reachability plus a running maximum: no Apery set involved."""
    reachable = [False] * (high + 1)
    reachable[0] = True
    for g in range(1, high + 1):
        reachable[g] = any(c <= g and reachable[g - c] for c in catalog)
    last, total = 0, 0
    for g in range(high + 1):
        if reachable[g]:
            last = g
        if g >= low:
            total += g - last
    return total


class DeadSpanTest(unittest.TestCase):
    def test_closed_form_equals_enumeration_on_random_catalogs_and_windows(self):
        rng = random.Random(20261129)
        for _ in range(200):
            size = rng.randint(1, 4)
            catalog = tuple(sorted({rng.randint(3, 90) for _ in range(size)}))
            low = rng.randint(0, 40)
            high = low + rng.randint(0, 260)
            enumerated = dead_gaps(catalog, low, high)
            self.assertEqual(
                dead_span(catalog, low, high),
                len(enumerated),
                f"span mismatch for {catalog} in [{low}, {high}]",
            )
            end = min(catalog[0], high + 1)
            self.assertEqual(
                enumerated,
                tuple(range(low, end)),
                f"dead set of {catalog} in [{low}, {high}] is not the initial segment",
            )

    def test_same_shortest_service_same_count_different_mass(self):
        # Three menus whose shortest service is 60, and nothing else in common.
        catalogs = [(60,), (60, 75), (60, 75, 120), (60, 90), (60, 61)]
        spans = {dead_span(c, 15, 240) for c in catalogs}
        masses = {phantom_mass(c, 15, 240) for c in catalogs}
        self.assertEqual(spans, {45}, "45 = 60 - 15: the count sees only min(C)")
        self.assertGreater(len(masses), 1, "the mass must separate these catalogs")

    def test_phantom_mass_is_the_exhaustive_sum(self):
        for catalog in [(30, 45), (60, 75, 120), (15, 40), (7,)]:
            key = catalog_key(catalog)
            self.assertEqual(phantom_mass(key, 15, 240), brute_mass(key, 15, 240))

    def test_window_floor_and_ceiling(self):
        self.assertEqual(dead_span((60, 75), 0, 1000), 60)
        self.assertEqual(dead_span((60, 75), 70, 1000), 0, "window starts above min(C)")
        self.assertEqual(dead_span((60, 75), 15, 59), 45, "window ends below min(C)")
        self.assertEqual(dead_span((60,), 15, 15), 1, "single dead length")

    def test_invalid_window_is_rejected(self):
        with self.assertRaises(InvalidInput):
            dead_span((60, 75), 100, 99)
        with self.assertRaises(InvalidInput):
            phantom_mass((60, 75), -1, 10)
        with self.assertRaises(InvalidInput):
            dead_span((60, 75), 0, 1440.0)


if __name__ == "__main__":
    unittest.main()
