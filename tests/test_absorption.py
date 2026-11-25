import unittest
from fractions import Fraction

from discrete_capacity.absorption import (
    Appointment,
    absorption_fraction,
    absorption_rate,
    day_delta,
    epsilon_from_observations,
    relative_absorption,
    slacks,
    zero_wait_slack,
)
from discrete_capacity.semigroup import InvalidInput


class AbsorptionTest(unittest.TestCase):
    def setUp(self):
        self.chain = (
            Appointment(0, 60, ("chair",)),
            Appointment(60, 120, ("chair",)),
            Appointment(130, 190, ("chair",)),
        )

    def test_slacks_are_published_including_negative(self):
        self.assertEqual(slacks(self.chain), (("chair", 0), ("chair", 10)))
        broken = (Appointment(0, 60, ("chair",)), Appointment(50, 110, ("chair",)))
        self.assertEqual(slacks(broken), (("chair", -10),))

    def test_declared_lag_consumes_slack(self):
        self.assertEqual(slacks(self.chain, {"chair": 5}), (("chair", -5), ("chair", 5)))
        self.assertEqual(zero_wait_slack(self.chain, {"chair": 5}), -5)

    def test_rate_is_a_fraction_not_an_average(self):
        self.assertEqual(absorption_rate(self.chain, 0), (2, 2))
        self.assertEqual(absorption_rate(self.chain, 10), (1, 2))
        self.assertEqual(absorption_rate(self.chain, 11), (0, 2))
        self.assertEqual(absorption_fraction(self.chain, 10), Fraction(1, 2))

    def test_no_transitions_means_none_not_zero(self):
        single = (Appointment(0, 60, ("chair",)),)
        self.assertIsNone(absorption_rate(single, 5))
        self.assertIsNone(zero_wait_slack(single))
        self.assertIsNone(absorption_fraction(single, 5))
        self.assertIsNone(day_delta((), 600))

    def test_relative_absorption_is_dimensionless(self):
        alpha = relative_absorption(self.chain, 600)
        self.assertEqual(alpha["chair"], Fraction(41, 18))

    def test_unchained_resources_are_not_averaged_together(self):
        citas = (
            Appointment(0, 60, ("chair",)),
            Appointment(60, 120, ("chair",)),
            Appointment(0, 30, ("steriliser",)),
            Appointment(30, 60, ("steriliser",)),
        )
        self.assertEqual(len(slacks(citas)), 2)
        self.assertEqual(set(relative_absorption(citas, 600)), {"chair", "steriliser"})

    def test_percentile_is_nearest_rank_and_empty_is_none(self):
        self.assertIsNone(epsilon_from_observations([]))
        self.assertEqual(epsilon_from_observations([5]), 5)
        self.assertEqual(epsilon_from_observations(list(range(1, 11)), 90), 9)
        self.assertEqual(epsilon_from_observations(list(range(1, 11)), 50), 5)

    def test_inverted_appointment_is_rejected(self):
        with self.assertRaises(InvalidInput):
            Appointment(60, 60, ("chair",))
        with self.assertRaises(InvalidInput):
            Appointment(60, 30, ("chair",))


if __name__ == "__main__":
    unittest.main()
