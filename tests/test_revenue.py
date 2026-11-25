import unittest

from discrete_capacity.revenue import (
    ranked,
    revenue_max,
    revenue_per_minute,
    revenue_table,
)
from discrete_capacity.semigroup import InvalidInput, max_representable


class RevenueTest(unittest.TestCase):
    def test_promotion_diverges_from_feasibility(self):
        services = [(30, 300), (45, 250)]
        amount, mix = revenue_max(services, 50)
        self.assertEqual(amount, 300)
        self.assertEqual(mix, (30,))
        self.assertEqual(max_representable((30, 45), 50), 45)

    def test_flat_rate_makes_capacity_and_revenue_coincide(self):
        services = [(60, 600), (75, 750), (120, 1200)]
        amount, _ = revenue_max(services, 370)
        self.assertEqual(amount, 3600)

    def test_a_cheap_short_service_is_refused_by_the_knapsack(self):
        services = [(60, 600), (75, 750), (120, 1200), (15, 80)]
        amount, mix = revenue_max(services, 370)
        self.assertEqual(amount, 3600)
        self.assertNotIn(15, mix)

    def test_a_premium_short_service_is_adopted(self):
        services = [(60, 600), (75, 750), (120, 1200), (15, 250)]
        amount, mix = revenue_max(services, 370)
        self.assertEqual(amount, 6000)
        self.assertTrue(all(d == 15 for d in mix))

    def test_table_is_monotone(self):
        rho = revenue_table([(30, 300), (45, 250)], 200)
        self.assertTrue(all(rho[i] <= rho[i + 1] for i in range(len(rho) - 1)))

    def test_recovery_prices_sum_to_the_reported_value(self):
        services = [(30, 300), (45, 250), (60, 610)]
        prices = dict(services)
        amount, mix = revenue_max(services, 137)
        self.assertEqual(sum(prices[d] for d in mix), amount)

    def test_rate_is_exact_and_reduced(self):
        self.assertEqual(revenue_per_minute(600, 60), (10, 1))
        self.assertEqual(revenue_per_minute(250, 45), (50, 9))

    def test_ranking_uses_exact_rates(self):
        ordered = ranked([(45, 250), (30, 300)])
        self.assertEqual(ordered[0][0], 30)  # 10 per minute beats 50/9
        self.assertEqual(ordered[0][2], (10, 1))

    def test_empty_services_are_rejected(self):
        with self.assertRaises(InvalidInput):
            revenue_max([], 60)

    def test_float_price_is_rejected(self):
        with self.assertRaises(InvalidInput):
            revenue_max([(30, 300.0)], 60)


if __name__ == "__main__":
    unittest.main()
