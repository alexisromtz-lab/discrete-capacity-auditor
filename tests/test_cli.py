import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=ROOT):
    return subprocess.run(
        [sys.executable, "-m", "discrete_capacity", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
    )


class CliTest(unittest.TestCase):
    def test_self_test_passes(self):
        result = run("--self-test")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SELF-TEST OK", result.stdout)

    def test_selftest_subcommand_matches_flag(self):
        self.assertEqual(run("selftest").returncode, 0)

    def test_shape_is_json(self):
        result = run("shape", "--catalog", "60,75,120")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["gcd"], 15)
        self.assertEqual(payload["apery_minutes"], [0, 75, 150, 225])
        self.assertEqual(payload["conductor_minutes"], 180)
        self.assertFalse(payload["collapsed"])

    def test_residue_of_fifty_is_five(self):
        result = run("residue", "--catalog", "30,45", "--gaps", "50,20")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["residue"], [5, 20])
        self.assertEqual(payload["usable"], [45, 0])

    def test_day_benchmark(self):
        result = run("day", "--catalog", "60,75,120", "--gaps", "50,35,20,110,25,45,70,15")
        payload = json.loads(result.stdout)
        self.assertEqual(payload["free_minutes"], 370)
        self.assertEqual(payload["usable_minutes"], 135)
        self.assertEqual(payload["recoverable_minutes"], 225)

    def test_design_ranks_the_gcd_first(self):
        result = run(
            "design",
            "--catalog", "60,75,120",
            "--gaps", "50,35,20,110,25,45,70,15",
            "--candidates", "15,20,30,45",
        )
        payload = json.loads(result.stdout)
        self.assertEqual(payload["collapse_duration"], 15)
        self.assertEqual(payload["candidates"][0]["duration"], 15)
        self.assertEqual(payload["candidates"][0]["usable_minutes"], 330)

    def test_absorb_reports_exact_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "day.json"
            path.write_text(
                json.dumps(
                    [
                        {"start": 0, "end": 60, "resources": ["chair"]},
                        {"start": 60, "end": 120, "resources": ["chair"]},
                        {"start": 130, "end": 190, "resources": ["chair"]},
                    ]
                ),
                encoding="utf-8",
            )
            result = run("absorb", "--appointments", str(path), "--epsilon", "10", "--close", "600")

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["absorption"], {"absorbing": 1, "total": 2})
        self.assertFalse(payload["absorbs_every_transition"])
        self.assertEqual(payload["day_delta"], 410)

    def test_day_from_sheets_reports_every_declared_day(self):
        with tempfile.TemporaryDirectory() as tmp:
            menu = Path(tmp) / "menu.csv"
            menu.write_text(
                "servicio,duracion_min,precio\nSesion 60,60,600\nSesion 90,90,\n",
                encoding="utf-8",
            )
            agenda = Path(tmp) / "agenda.csv"
            agenda.write_text(
                "fecha,inicio,fin\n"
                "2026-11-02,09:00,10:00\n"
                "2026-11-02,10:40,11:00\n"
                "2026-11-03,09:30,10:00\n",
                encoding="utf-8",
            )
            result = run(
                "day", "--menu", str(menu), "--agenda", str(agenda),
                "--open", "09:00", "--close", "12:00",
            )

        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["catalog"], [60, 90])
        self.assertEqual(payload["declared_days"], 2)
        # day 1 frees (0, 40, 60); day 2 frees (30, 120) inside [09:00, 12:00]
        self.assertEqual(payload["free_minutes"], 250)
        self.assertEqual(payload["compact_recoverable_minutes"], 30 + 30)
        # 90 min has no rate, so the only sellable block is a 60: nothing to gain
        self.assertEqual(payload["compact_revenue_gain"], 0)

    def test_report_from_sheets_is_byte_identical_between_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            menu = Path(tmp) / "menu.csv"
            menu.write_text("duracion_min,precio\n60,600\n75,\n120,1200\n", encoding="utf-8")
            agenda = Path(tmp) / "agenda.csv"
            agenda.write_text("gap_min\n50\n35\n110\n", encoding="utf-8")
            pages = []
            for index in range(2):
                out = Path(tmp) / f"audit{index}.html"
                result = run(
                    "report", "--menu", str(menu), "--agenda", str(agenda),
                    "--candidates", "15,30", "--out", str(out),
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                pages.append(out.read_bytes())
        self.assertEqual(pages[0], pages[1])
        self.assertIn(b"NO_COTIZADO", pages[0])

    def test_services_flag_merges_over_the_sheet_rate_by_rate(self):
        with tempfile.TemporaryDirectory() as tmp:
            menu = Path(tmp) / "menu.csv"
            menu.write_text("duracion_min,precio\n60,600\n120,1200\n", encoding="utf-8")
            agenda = Path(tmp) / "agenda.csv"
            agenda.write_text("gap_min\n50\n35\n20\n", encoding="utf-8")
            # 60 at 900 overrides the sheet; 30 is not sold yet, so its rate is a
            # candidate's hypothetical price. Both in one flag.
            result = run(
                "day", "--menu", str(menu), "--agenda", str(agenda),
                "--services", "60:900,30:300",
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["catalog"], [60, 120])
        # A rate never adds a duration to the catalog, and a rate for a duration
        # the menu does not sell never becomes today's revenue: no gap fits 60.
        self.assertNotIn(30, payload["catalog"])
        self.assertEqual(payload["compact_revenue_as_it_stands"], 0)
        # 105 contiguous minutes fit exactly one 60-minute service at the rate the
        # flag merged over the sheet (900), not the 600 the sheet quoted.
        self.assertEqual(payload["compact_revenue"], 900)

    def test_gaps_and_agenda_together_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            agenda = Path(tmp) / "agenda.csv"
            agenda.write_text("gap_min\n50\n", encoding="utf-8")
            result = run(
                "day", "--catalog", "60,75,120", "--gaps", "50",
                "--agenda", str(agenda),
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("one agenda, one subject", result.stderr)

    def test_malformed_sheet_returns_one(self):
        with tempfile.TemporaryDirectory() as tmp:
            menu = Path(tmp) / "menu.csv"
            menu.write_text("duracion_min,precio\n60,600.50\n", encoding="utf-8")
            result = run("day", "--menu", str(menu), "--gaps", "50")
        self.assertEqual(result.returncode, 1)
        self.assertIn("fractional", result.stderr)

    def test_catalog_may_not_add_durations_the_menu_does_not_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            menu = Path(tmp) / "menu.csv"
            menu.write_text("duracion_min,precio\n60,600\n", encoding="utf-8")
            result = run(
                "day", "--menu", str(menu), "--catalog", "60,90", "--gaps", "50",
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("[90]", result.stderr)

    def test_invalid_input_returns_one(self):
        self.assertEqual(run("shape", "--catalog", "60,0").returncode, 1)
        self.assertEqual(run("residue", "--catalog", "abc", "--gaps", "50").returncode, 1)

    def test_no_command_returns_one(self):
        self.assertEqual(run().returncode, 1)


if __name__ == "__main__":
    unittest.main()
