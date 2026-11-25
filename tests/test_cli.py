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

    def test_invalid_input_returns_one(self):
        self.assertEqual(run("shape", "--catalog", "60,0").returncode, 1)
        self.assertEqual(run("residue", "--catalog", "abc", "--gaps", "50").returncode, 1)

    def test_no_command_returns_one(self):
        self.assertEqual(run().returncode, 1)


if __name__ == "__main__":
    unittest.main()
