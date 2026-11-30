"""The report must not invent a number, and must not drift between two runs.

The load-bearing case is the tariff sheet: it quotes durations the menu does not
sell yet, and those are candidates. Counting them as part of today's revenue
would credit the menu with money it cannot charge today.
"""

import re
import unittest

from discrete_capacity import InvalidInput
from discrete_capacity.day import day_report
from discrete_capacity.report import render_html

CATALOG = (60, 75, 120)
GAPS = (50, 35, 20, 110, 25, 45, 70, 15)
TARIFF = ((60, 600), (75, 750), (120, 1200), (15, 250))


def text_of(page: str) -> str:
    body = page.split("<main>")[1]
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body))


class ReportTest(unittest.TestCase):
    def test_same_inputs_same_bytes(self):
        first = render_html(CATALOG, GAPS, TARIFF, (15, 20, 30, 45, 90))
        second = render_html(CATALOG, GAPS, TARIFF, (15, 20, 30, 45, 90))
        self.assertEqual(first, second)
        self.assertNotIn("<script", first.lower(), "the report must be inert")

    def test_headline_matches_the_day_accounting(self):
        report = day_report(CATALOG, GAPS)
        page = text_of(render_html(CATALOG, GAPS))
        self.assertIn(str(report["usable_minutes"]), page)
        self.assertIn(str(report["actual_residue"]), page)
        self.assertIn(str(report["recoverable_minutes"]), page)
        self.assertIn(f"{report['usable_minutes']} min vendibles", page)

    def test_tariff_for_a_duration_outside_the_menu_is_not_today_revenue(self):
        page = text_of(render_html(CATALOG, GAPS, TARIFF, (15,)))
        # 70 min -> one 60; 110 min -> one 75. The 15-minute tariff is a candidate only.
        self.assertIn("Ingreso de hoy, con las tarifas del catálogo actual: 1 350 MXN", page)
        self.assertIn("+4 150 MXN", page, "adding 15 min must show its own gain")

    def test_unpriced_candidate_is_named_not_estimated(self):
        page = text_of(render_html(CATALOG, GAPS, TARIFF, (20,)))
        # 20 is not sold at all: naming it NO_COTIZADO would suggest a rate is missing
        # from a service the studio offers, and invite filling it with an average.
        self.assertIn("20 min 5 300 +165 19 FUERA DEL MENÚ FUERA DEL MENÚ", page)
        self.assertNotIn("NO_COTIZADO NO_COTIZADO", page)

    def test_a_candidate_may_carry_its_own_hypothetical_rate(self):
        quoted = TARIFF + ((20, 300),)
        page = text_of(render_html(CATALOG, GAPS, quoted, (20,)))
        # The 20-minute rate is a candidate: it must not leak into today's revenue.
        self.assertIn("Ingreso de hoy, con las tarifas del catálogo actual: 1 350 MXN", page)
        self.assertIn("20 min 5 300 +165 19", page)
        self.assertIn("4 500 MXN +3 150 MXN", page, "the candidate's own rate prices its gain")

    def test_a_sold_duration_without_a_rate_is_disclosed(self):
        page = text_of(render_html(CATALOG, GAPS, ((60, 600), (75, 750)), ()))
        self.assertIn("Sin tarifa en la hoja: 120 min", page)
        self.assertIn("no se estima", page)

    def test_nothing_is_disclosed_as_unpriced_when_the_menu_has_no_rates(self):
        page = text_of(render_html(CATALOG, GAPS))
        self.assertNotIn("Sin tarifa en la hoja", page)

    def test_menu_without_any_tariff_says_so(self):
        page = text_of(render_html(CATALOG, GAPS, ((15, 250),), (15,)))
        self.assertIn("el ingreso de hoy queda NO_COTIZADO", page)

    def test_title_is_escaped(self):
        page = render_html(CATALOG, GAPS, title="<b>Huecos</b> & brechas")
        self.assertIn("&lt;b&gt;Huecos&lt;/b&gt; &amp; brechas", page)
        self.assertNotIn("<b>Huecos</b>", page)

    def test_candidates_inside_the_catalog_are_ignored_not_duplicated(self):
        page = text_of(render_html(CATALOG, GAPS, candidates=(60, 15)))
        self.assertIn("15 min", page)
        self.assertNotIn("60 min 15", page)

    def test_compaction_card_is_the_per_day_bound_not_the_merged_one(self):
        card = re.compile(r"Recuperable compactando</p>\s*<p class=\"v\">(\d+)<small>")
        merged = card.search(render_html(CATALOG, (50, 110)))
        split = card.search(render_html(CATALOG, (50, 110), days=((50,), (110,))))
        self.assertEqual(merged.group(1), "75")
        self.assertEqual(split.group(1), "0", "nothing to compact inside either day")

    def test_every_declared_day_is_named(self):
        page = text_of(render_html(CATALOG, (50, 110), TARIFF, days=((50,), (110,))))
        self.assertIn("2 jornadas", page)
        self.assertIn("por las 2 jornadas declaradas", page)

    def test_compaction_money_without_rates_is_unpriced(self):
        page = text_of(render_html(CATALOG, GAPS, days=(GAPS,)))
        self.assertIn("Compactar la agenda", page)
        self.assertIn("NO_COTIZADO", page)

    def test_compaction_money_with_rates_is_a_number(self):
        page = text_of(render_html(CATALOG, GAPS, TARIFF, days=(GAPS,)))
        # 225 recoverable minutes inside one day; the knapsack turns them into money.
        self.assertRegex(page, r"Compactar la agenda: resecuenciar citas ya vendidas 225 min [\d ]+ MXN")

    def test_rejects_a_day_without_gaps(self):
        with self.assertRaises(InvalidInput):
            render_html(CATALOG, ())


if __name__ == "__main__":
    unittest.main()
