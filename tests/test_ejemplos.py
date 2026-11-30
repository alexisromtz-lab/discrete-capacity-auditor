"""The three sample audits must regenerate byte for byte from their sheets.

They are the sales asset, so a stale file is a wrong promise shown to a client:
the sample has to be the output of the code that ships, not yesterday's output.
"""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from discrete_capacity.cli import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "ejemplos"

CASES = {
    "padel": ("08:00", "22:00", "30,45", "30:300,45:380"),
    "barberia": ("10:00", "20:00", "15,90", "15:150,90:600"),
    "spa": ("08:00", "20:00", "30,120", "30:300,120:1200"),
}


class SamplesTest(unittest.TestCase):
    def test_samples_regenerate_byte_for_byte(self):
        for name, (opens, closes, candidates, services) in CASES.items():
            with self.subTest(sample=name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "audit.html"
                with contextlib.redirect_stdout(io.StringIO()):
                    code = main(
                        [
                            "report",
                            "--menu", str(SAMPLES / name / "menu.csv"),
                            "--agenda", str(SAMPLES / name / "agenda.csv"),
                            "--open", opens,
                            "--close", closes,
                            "--candidates", candidates,
                            "--services", services,
                            "--out", str(out),
                        ]
                    )
                self.assertEqual(code, 0)
                self.assertEqual(
                    out.read_bytes(),
                    (SAMPLES / name / "audit.html").read_bytes(),
                    f"ejemplos/{name}/audit.html is stale: regenerate it with the "
                    "command in ejemplos/README.md",
                )

    def test_the_spa_sample_shows_what_a_missing_rate_looks_like(self):
        page = (SAMPLES / "spa" / "audit.html").read_text(encoding="utf-8")
        self.assertIn("Sin tarifa en la hoja: <b>90 min</b>", page)
        self.assertNotIn("NO_COTIZADO NO_COTIZADO", page)

    def test_samples_are_inert(self):
        for name in CASES:
            page = (SAMPLES / name / "audit.html").read_text(encoding="utf-8").lower()
            self.assertNotIn("<script", page)
            self.assertNotIn("http://", page.replace("http://www.w3.org", ""))
            self.assertNotIn("https://", page)


if __name__ == "__main__":
    unittest.main()
