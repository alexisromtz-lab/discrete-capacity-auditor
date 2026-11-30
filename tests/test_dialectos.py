"""The six sheets a real studio actually exports, read without a single dependency.

Every case here is a dialect that exists in the wild: Excel in Spanish with a
semicolon and a BOM, an AgendaPro/Fresha export carrying cancelled appointments,
a Google Calendar CSV with AM/PM, and a studio's own JSON. The falsifiers at the
bottom prove the reader still refuses corrupt data with the file and the line.

The load-bearing invariant is the ingest receipt:
``rows_read == rows_active + rows_cancelled``. A reader that silently drops a row
shrinks the free time it publishes, and the owner has no way to notice.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from discrete_capacity import InvalidInput, clock, read_agenda, read_menu

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-m", "discrete_capacity", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


class DialectCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def sheet(self, name, text, encoding="utf-8"):
        path = self.dir / name
        path.write_text(text, encoding=encoding)
        return str(path)

    def assert_balances(self, receipt):
        self.assertEqual(
            receipt.rows_read,
            receipt.rows_active + receipt.rows_cancelled,
            f"{receipt.source}: {receipt.as_dict()}",
        )


class ExcelEsMxTest(DialectCase):
    """Excel in Spanish: semicolons, a BOM, `$1,200.00 MXN`, accented headers."""

    def test_semicolon_bom_and_currency_are_the_same_sheet(self):
        path = self.sheet(
            "menu.csv",
            "Servicio;Duración Mín.;Precio\n"
            'Pádel 60;60;"$1,200.00 MXN"\n'
            "Pádel 90;90;$1,800\n"
            "Pádel 120;120;N/A\n",
            encoding="utf-8-sig",
        )
        menu = read_menu(path)
        self.assertEqual(menu.catalog, (60, 90, 120))
        self.assertEqual(menu.prices, ((60, 1200), (90, 1800)))
        self.assertEqual(menu.unpriced, (120,))
        self.assertEqual(menu.receipt.rows_unpriced, 1)
        self.assert_balances(menu.receipt)

    def test_the_comma_inside_a_price_is_a_thousands_separator(self):
        path = self.sheet(
            "menu.csv",
            "Duración;Tarifa\n60;1,200\n90;1,200,000.00\n120;600.00\n",
        )
        self.assertEqual(
            read_menu(path).prices,
            ((60, 1200), (90, 1200000), (120, 600)),
        )

    def test_a_decimal_comma_is_refused_not_guessed(self):
        path = self.sheet("menu.csv", "Duración;Tarifa\n60;600,50\n")
        with self.assertRaises(InvalidInput) as caught:
            read_menu(path)
        self.assertIn("row 2", str(caught.exception))


class AgendaProTest(DialectCase):
    """An AgendaPro/Fresha export: a `Estado` column with two cancelled appointments."""

    AGENDA = (
        "Fecha,Inicio,Fin,Estado\n"
        "2026-11-24,08:00,09:00,Confirmada\n"
        "2026-11-24,09:30,10:30,Cancelada\n"
        "2026-11-24,11:00,12:00,No-show\n"
        "2026-11-24,12:00,14:00,Confirmada\n"
    )

    def test_cancelled_rows_free_their_span_and_are_counted(self):
        agenda = read_agenda(self.sheet("agenda.csv", self.AGENDA), "08:00", "20:00")
        # Window 08:00-20:00 = 720. Blocking only 08:00-09:00 and 12:00-14:00 leaves
        # 0 before the first, 09:00-12:00 and 14:00-20:00 free: 0 + 180 + 360 = 540.
        self.assertEqual(agenda.days, ((0, 180, 360),))
        self.assertEqual(agenda.receipt.rows_cancelled, 2)
        self.assertEqual(agenda.receipt.rows_active, 2)
        self.assert_balances(agenda.receipt)

    def test_dropping_the_cancelled_rows_instead_of_reading_them_would_show(self):
        """The falsifier for the whole feature: ignore `Estado` and the day is wrong."""
        ignoring = (
            "Fecha,Inicio,Fin\n"
            "2026-11-24,08:00,09:00\n"
            "2026-11-24,12:00,14:00\n"
        )
        agenda = read_agenda(self.sheet("plain.csv", ignoring), "08:00", "20:00")
        self.assertEqual(agenda.days, ((0, 180, 360),))
        self.assertEqual(agenda.receipt.rows_read, 2)
        self.assertEqual(agenda.receipt.rows_cancelled, 0)

    def test_a_day_whose_every_appointment_is_cancelled_is_a_free_day(self):
        only_cancelled = (
            "Fecha,Inicio,Fin,Estado\n"
            "2026-11-25,10:00,11:00,Cancelada\n"
            "2026-11-25,12:00,13:00,cancelado\n"
        )
        agenda = read_agenda(self.sheet("agenda.csv", only_cancelled), "10:00", "16:00")
        self.assertEqual(agenda.days, ((360,),))
        self.assert_balances(agenda.receipt)


class GoogleCalendarTest(DialectCase):
    """Google Calendar CSV: `Subject,Start Time,End Time`, 12-hour clocks."""

    def test_am_pm_and_seconds_normalise_to_the_same_minutes(self):
        agenda = read_agenda(
            self.sheet(
                "gcal.csv",
                "Subject,Start Time,End Time\n"
                "Corte,08:00:00,09:00:00\n"
                "Tinte,02:30 PM,04:00 PM\n",
            ),
            "8:00 AM",
            "8:00 PM",
        )
        # 08:00-09:00 and 14:30-16:00 booked inside a 720-minute day: nothing before
        # the first appointment, 330 minutes between them and 240 after the last.
        self.assertEqual(agenda.days, ((0, 330, 240),))
        self.assertEqual(agenda.receipt.rows_read, 2)

    def test_clock_accepts_the_shapes_a_calendar_writes(self):
        for text, expected in (
            ("9:30", 570),
            ("09:30", 570),
            ("08:00:00", 480),
            ("8:00 a.m.", 480),
            ("2:30 PM", 870),
            ("12:00 AM", 0),
            ("12:30 p.m.", 750),
            ("570", 570),
        ):
            self.assertEqual(clock(text, "t"), expected, text)


class StudioJsonTest(DialectCase):
    """A studio's own JSON: the rate is absent, so the duration stays NO_COTIZADO."""

    def test_json_without_a_rate_is_unpriced_not_zero(self):
        path = self.dir / "menu.json"
        path.write_text(
            json.dumps(
                {
                    "menu": [
                        {"servicio": "Sesión 50", "duracion_min": 50, "precio": "350 MXN"},
                        {"servicio": "Sesión 60", "duracion_min": 60, "precio": None},
                        {"servicio": "Sesión 90", "duracion_min": 90, "precio": ""},
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        menu = read_menu(str(path))
        self.assertEqual(menu.catalog, (50, 60, 90))
        self.assertEqual(menu.prices, ((50, 350),))
        self.assertEqual(menu.unpriced, (60, 90))
        self.assertEqual(menu.receipt.rows_unpriced, 2)

    def test_json_agenda_with_dates_and_a_cancellation(self):
        path = self.dir / "agenda.json"
        path.write_text(
            json.dumps(
                {
                    "citas": [
                        {"fecha": "2026-11-24", "inicio": "09:00", "fin": "10:00"},
                        {"fecha": "2026-11-24", "inicio": "10:00", "fin": "11:00", "estado": "Cancelada"},
                    ]
                }
            ),
            encoding="utf-8",
        )
        agenda = read_agenda(str(path), "09:00", "11:00")
        self.assertEqual(agenda.days, ((0, 60),))
        self.assertEqual(agenda.receipt.rows_cancelled, 1)
        self.assert_balances(agenda.receipt)


class FalsifierTest(DialectCase):
    """Corrupt data stays RC 1, and the message names the file and the line."""

    def test_inverted_interval_is_rejected_with_its_line(self):
        path = self.sheet(
            "agenda.csv",
            "Fecha,Inicio,Fin\n"
            "2026-11-24,09:00,10:00\n"
            "2026-11-24,12:00,11:00\n",
        )
        with self.assertRaises(InvalidInput) as caught:
            read_agenda(path, "08:00", "20:00")
        message = str(caught.exception)
        self.assertIn("row 3", message)
        self.assertIn("before it starts", message)

    def test_negative_price_is_rejected_with_its_line(self):
        path = self.sheet("menu.csv", "Duracion,Precio\n60,-500\n")
        with self.assertRaises(InvalidInput) as caught:
            read_menu(path)
        self.assertIn("row 2", str(caught.exception))
        self.assertIn("negative price", str(caught.exception))

    def test_cli_returns_one_and_names_the_line(self):
        path = self.sheet(
            "agenda.csv",
            "Fecha,Inicio,Fin\n"
            "2026-11-24,09:00,10:00\n"
            "2026-11-24,12:00,11:00\n",
        )
        result = run("report", "--catalog", "60,90", "--agenda", path, "--open", "08:00", "--close", "20:00")
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("row 3", result.stderr)

    def test_a_row_with_more_cells_than_the_header_is_not_swallowed(self):
        path = self.sheet("menu.csv", "Duracion,Precio\n60,$1,200.00\n")
        with self.assertRaises(InvalidInput) as caught:
            read_menu(path)
        self.assertIn("more cells than the header", str(caught.exception))


class ReceiptTest(DialectCase):
    def test_the_receipt_reaches_the_report_as_json(self):
        menu = self.sheet("menu.csv", "Duracion,Precio\n60,600\n90,\n")
        agenda = self.sheet(
            "agenda.csv",
            "Fecha,Inicio,Fin,Estado\n"
            "2026-11-24,09:00,10:00,Confirmada\n"
            "2026-11-24,10:30,11:00,Cancelada\n",
        )
        result = run("report", "--menu", menu, "--agenda", agenda, "--open", "09:00", "--close", "12:00",
                     "--out", str(self.dir / "out.html"))
        self.assertEqual(result.returncode, 0, result.stderr)
        receipts = json.loads(result.stdout)["ingest"]
        self.assertEqual([r["kind"] for r in receipts], ["menu", "appointments"])
        self.assertEqual(receipts[0]["rows_unpriced"], 1)
        self.assertEqual(receipts[1]["rows_cancelled_released"], 1)
        for receipt in receipts:
            self.assertEqual(
                receipt["rows_read"],
                receipt["rows_active"] + receipt["rows_cancelled_released"],
            )

    def test_the_receipt_is_printed_in_the_page(self):
        menu = self.sheet("menu.csv", "Duracion,Precio\n60,600\n")
        agenda = self.sheet("agenda.csv", "Fecha,Inicio,Fin,Estado\n2026-11-24,09:00,10:00,Cancelada\n")
        page = run("report", "--menu", menu, "--agenda", agenda, "--open", "09:00", "--close", "12:00")
        self.assertEqual(page.returncode, 0, page.stderr)
        self.assertIn("Recibo de ingesta", page.stdout)
        self.assertIn("1 fila leída = 0 activas + 1 cancelada", page.stdout)


if __name__ == "__main__":
    unittest.main()
