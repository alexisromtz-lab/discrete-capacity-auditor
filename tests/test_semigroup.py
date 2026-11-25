import random
import unittest

from discrete_capacity.semigroup import (
    InvalidInput,
    apery,
    catalog_key,
    dead_gaps,
    max_representable,
    normalize,
    residue,
    residue_ceiling,
    residues,
    shape,
)


def brute(catalog, upto):
    reachable = [False] * (upto + 1)
    reachable[0] = True
    for g in range(1, upto + 1):
        reachable[g] = any(c <= g and reachable[g - c] for c in catalog)
    out, last = [], 0
    for g in range(upto + 1):
        if reachable[g]:
            last = g
        out.append(g - last)
    return out


class ResidueTest(unittest.TestCase):
    def test_residue_of_fifty_with_thirty_and_forty_five_is_five(self):
        self.assertEqual(residue((30, 45), 50), 5)
        self.assertEqual(max_representable((30, 45), 50), 45)

    def test_every_gap_below_the_minimum_is_fully_dead(self):
        for g in range(15, 30):
            self.assertEqual(residue((30, 45), g), g)

    def test_every_gap_above_the_minimum_leaves_exactly_g_mod_gcd(self):
        for g in range(30, 300):
            self.assertEqual(residue((30, 45), g), g % 15)

    def test_matches_independent_brute_force_on_random_catalogs(self):
        rng = random.Random(1)
        for _ in range(20):
            catalog = tuple(sorted({rng.randint(4, 90) for _ in range(rng.randint(2, 4))}))
            if len(catalog) < 2:
                catalog = tuple(sorted(set(catalog) | {catalog[0] + 5}))
            expected = brute(catalog, 240)
            got = [residue(catalog, g) for g in range(241)]
            self.assertEqual(got, expected, catalog)

    def test_residues_matches_pointwise_residue(self):
        catalog = (60, 75, 120)
        self.assertEqual(residues(catalog, 120), tuple(residue(catalog, g) for g in range(121)))


class ShapeTest(unittest.TestCase):
    def test_studio_catalog_structure(self):
        info = shape((60, 75, 120))
        self.assertEqual(info.gcd, 15)
        self.assertEqual(info.base, (4, 5, 8))
        self.assertEqual(info.apery_minutes, (0, 75, 150, 225))
        self.assertEqual(info.frobenius_units, 11)
        self.assertEqual(info.conductor_minutes, 180)
        self.assertFalse(info.collapsed)

    def test_every_dead_length_is_below_the_minimum_block(self):
        dead = dead_gaps((60, 75, 120), 15, 240)
        self.assertEqual(len(dead), 45)
        self.assertTrue(all(g < 60 for g in dead))
        self.assertEqual(dead, tuple(range(15, 60)))

    def test_residue_ceiling_is_fifty_nine(self):
        self.assertEqual(residue_ceiling((60, 75, 120), 15, 240), 59)

    def test_after_the_conductor_the_residue_is_exactly_g_mod_gcd(self):
        for g in range(180, 361):
            self.assertEqual(residue((60, 75, 120), g), g % 15)

    def test_catalog_containing_the_gcd_is_collapsed(self):
        info = shape((15, 60, 75, 120))
        self.assertTrue(info.collapsed)
        self.assertEqual(info.conductor_minutes, 0)
        self.assertEqual(apery((1, 4, 5, 8)), (0,))

    def test_normalize_is_gcd_first(self):
        self.assertEqual(normalize((60, 75, 120)), (15, (4, 5, 8)))
        self.assertEqual(normalize(catalog_key([45, 30, 30])), (15, (2, 3)))


class InputTest(unittest.TestCase):
    def test_floats_zero_and_negatives_are_rejected(self):
        for bad in ([30.0, 45], [0, 30], [], 30, [30, -15], [True, 30]):
            with self.assertRaises(InvalidInput):
                residue(bad, 50)

    def test_float_gap_is_rejected(self):
        with self.assertRaises(InvalidInput):
            residue((30, 45), 50.5)

    def test_negative_gap_is_rejected(self):
        with self.assertRaises(InvalidInput):
            residue((30, 45), -1)

    def test_catalog_key_deduplicates_and_sorts(self):
        self.assertEqual(catalog_key([45, 30, 45]), (30, 45))


if __name__ == "__main__":
    unittest.main()
