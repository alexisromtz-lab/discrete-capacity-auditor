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
        self.assertIn("20 min 5 300 +165 19 NO_COTIZADO NO_COTIZADO", page)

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

    def test_rejects_a_day_without_gaps(self):
        with self.assertRaises(InvalidInput):
            render_html(CATALOG, ())


if __name__ == "__main__":
    unittest.main()
