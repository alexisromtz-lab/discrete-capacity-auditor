"""The sheets are a reader, not a measurement: it either yields exact integers or rejects.

The load-bearing case is the blank price. A tariff sheet with a missing rate is the
normal state of a small studio's export, and the only honest reading is
"this duration exists and its rate does not". A reader that imputes a zero, an
average or a neighbour's rate has invented the number a report would then bill.
"""

import json
import tempfile
import unittest
from pathlib import Path

from discrete_capacity import InvalidInput, clock, read_agenda, read_menu

MENU_CSV = """servicio,duracion_min,precio
Padel 60,60,600
Padel 75,75,
Padel 120,120,1200.00
"""

AGENDA_CSV = """fecha,inicio,fin
2026-11-02,09:00,10:00
2026-11-02,10:40,11:00
2026-11-02,11:15,12:30
2026-11-03,10:00,11:00
2026-11-03,11:10,11:40
"""


class SheetCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def sheet(self, name, text):
        path = self.dir / name
        path.write_text(text, encoding="utf-8")
        return path


class MenuTest(SheetCase):
    def test_blank_price_is_unpriced_not_zero(self):
        menu = read_menu(self.sheet("menu.csv", MENU_CSV))
        self.assertEqual(menu.catalog, (60, 75, 120))
        self.assertEqual(menu.prices, ((60, 600), (120, 1200)))
        self.assertEqual(menu.unpriced, (75,))
        self.assertNotIn(75, menu.price_map)

    def test_exact_decimal_with_zero_fraction_is_accepted(self):
        menu = read_menu(self.sheet("menu.csv", MENU_CSV))
        self.assertEqual(menu.price_map[120], 1200)

    def test_fractional_price_is_rejected_not_rounded(self):
        path = self.sheet("menu.csv", "duracion_min,precio\n60,600.50\n")
        with self.assertRaises(InvalidInput) as caught:
            read_menu(path)
        self.assertIn("fractional", str(caught.exception))

    def test_menu_without_a_price_column_is_entirely_unpriced(self):
        menu = read_menu(self.sheet("menu.csv", "duracion_min\n30\n45\n"))
        self.assertEqual(menu.catalog, (30, 45))
        self.assertEqual(menu.prices, ())
        self.assertEqual(menu.unpriced, (30, 45))

    def test_one_duration_two_rates_is_not_a_sheet(self):
        path = self.sheet("menu.csv", "duracion_min,precio\n60,600\n60,700\n")
        with self.assertRaises(InvalidInput) as caught:
            read_menu(path)
        self.assertIn("twice", str(caught.exception))

    def test_rejects_non_positive_duration_and_negative_price(self):
        for body in ("duracion_min,precio\n0,600\n", "duracion_min,precio\n60,-1\n"):
            with self.assertRaises(InvalidInput):
                read_menu(self.sheet("menu.csv", body))

    def test_json_list_and_json_object_agree(self):
        records = [
            {"servicio": "A", "duracion_min": 60, "precio": 600},
            {"servicio": "B", "duracion_min": 75, "precio": None},
        ]
        listed = read_menu(self.sheet("menu.json", json.dumps(records)))
        wrapped = read_menu(self.sheet("menu2.json", json.dumps({"menu": records})))
        self.assertEqual(listed, wrapped)
        self.assertEqual(listed.unpriced, (75,))

    def test_missing_file_and_unknown_extension_are_rejected(self):
        with self.assertRaises(InvalidInput):
            read_menu(self.dir / "nope.csv")
        with self.assertRaises(InvalidInput):
            read_menu(self.sheet("menu.txt", "duracion_min,precio\n60,600\n"))


class AgendaTest(SheetCase):
    def test_appointments_become_free_spans_day_by_day(self):
        agenda = read_agenda(self.sheet("agenda.csv", AGENDA_CSV), "09:00", "14:00")
        self.assertEqual(agenda.kind, "appointments")
        self.assertEqual(agenda.days, ((0, 40, 15, 90), (60, 10, 140)))
        self.assertEqual(agenda.total_minutes, 355)

    def test_window_is_required_for_appointments(self):
        with self.assertRaises(InvalidInput) as caught:
            read_agenda(self.sheet("agenda.csv", AGENDA_CSV))
        self.assertIn("opening window", str(caught.exception))

    def test_free_spans_can_be_declared_directly(self):
        agenda = read_agenda(
            self.sheet("gaps.csv", "fecha,gap_min\n2026-11-02,35\n2026-11-02,20\n2026-11-03,50\n")
        )
        self.assertEqual(agenda.days, ((35, 20), (50,)))
        self.assertEqual(agenda.gaps, (35, 20, 50))

    def test_overlap_is_rejected(self):
        text = "fecha,inicio,fin\n2026-11-02,09:00,10:00\n2026-11-02,09:30,10:30\n"
        with self.assertRaises(InvalidInput) as caught:
            read_agenda(self.sheet("a.csv", text), 540, 840)
        self.assertIn("overlapping", str(caught.exception))

    def test_appointment_outside_the_declared_day_is_rejected(self):
        text = "fecha,inicio,fin\n2026-11-02,08:00,09:00\n"
        with self.assertRaises(InvalidInput):
            read_agenda(self.sheet("a.csv", text), 540, 840)

    def test_a_full_day_is_zero_free_minutes_not_an_empty_day(self):
        agenda = read_agenda(
            self.sheet("a.csv", "fecha,inicio,fin\n2026-11-02,09:00,14:00\n"), 540, 840
        )
        self.assertEqual(agenda.days, ((0,),))

    def test_per_row_window_wins_over_the_flags(self):
        text = (
            "fecha,apertura,cierre,inicio,fin\n"
            "2026-11-02,08:00,10:00,08:00,09:00\n"
            "2026-11-02,08:00,10:00,09:10,09:30\n"
        )
        agenda = read_agenda(self.sheet("a.csv", text), 540, 840)
        self.assertEqual(agenda.days, ((0, 10, 30),))

    def test_two_windows_on_one_day_is_rejected(self):
        text = (
            "fecha,apertura,cierre,inicio,fin\n"
            "2026-11-02,08:00,10:00,08:00,09:00\n"
            "2026-11-02,09:00,11:00,09:30,10:00\n"
        )
        with self.assertRaises(InvalidInput) as caught:
            read_agenda(self.sheet("a.csv", text))
        self.assertIn("two different windows", str(caught.exception))


class ClockTest(unittest.TestCase):
    def test_hh_mm_and_minutes_agree(self):
        self.assertEqual(clock("09:30", "t"), 570)
        self.assertEqual(clock(570, "t"), 570)
        self.assertEqual(clock(" 9:30 ", "t"), 570)

    def test_rejects_impossible_times(self):
        for bad in ("09:60", "-1:00", "9:5:0"):
            with self.assertRaises(InvalidInput):
                clock(bad, "t")


if __name__ == "__main__":
    unittest.main()
