"""Internal falsifier suite. ``python -m discrete_capacity --self-test``.

The reference for the semigroup is an independent brute force (unbounded coin
reachability plus a running maximum), never the Apery machinery under test: an
instrument that checks itself against itself measures nothing.
"""

from __future__ import annotations

import random
import sys
import tempfile
from fractions import Fraction
from pathlib import Path

from .absorption import (
    Appointment,
    absorption_rate,
    epsilon_from_observations,
    zero_wait_slack,
)
from .day import actual_residue, compact_minutes, compact_revenue, recoverable_minutes, structural_floor
from .design import dominates, measure, verify_collapse
from .ingest import read_agenda, read_menu
from .revenue import revenue_max
from .semigroup import (
    InvalidInput,
    apery,
    dead_gaps,
    dead_span,
    max_representable,
    normalize,
    phantom_mass,
    residue,
    residue_ceiling,
    shape,
)


def brute(catalog: tuple[int, ...], upto: int) -> list[int]:
    """Reachability by coin change, then residue as a running remainder. Independent of Apery."""
    reachable = [False] * (upto + 1)
    reachable[0] = True
    for g in range(1, upto + 1):
        reachable[g] = any(c <= g and reachable[g - c] for c in catalog)
    out = []
    last = 0
    for g in range(upto + 1):
        if reachable[g]:
            last = g
        out.append(g - last)
    return out


def run() -> int:
    checks = 0
    failures: list[str] = []

    def check(condition: bool, label: str) -> None:
        nonlocal checks
        checks += 1
        if not condition:
            failures.append(label)

    # 1. Brute force agreement on 20 random catalogs.
    rng = random.Random(20261125)
    for _ in range(20):
        size = rng.randint(2, 4)
        catalog = tuple(sorted({rng.randint(4, 90) for _ in range(size)}))
        if len(catalog) < 2:
            catalog = tuple(sorted(set(catalog) | {catalog[0] + 7}))
        expected = brute(catalog, 240)
        for g, want in enumerate(expected):
            check(residue(catalog, g) == want, f"brute {catalog} g={g} want {want} got {residue(catalog, g)}")

    # 2. The {30, 45} falsifier: the residue of a 50-minute gap is 5, never 20.
    c = (30, 45)
    check(normalize(c)[0] == 15, "{30,45} gcd must be 15")
    check(residue(c, 50) == 5, "residue({30,45}, 50) must be 5")
    check(max_representable(c, 50) == 45, "max_representable({30,45}, 50) must be 45")
    for g in range(15, 30):
        check(residue(c, g) == g, f"gap {g} must be 100% dead in {{30,45}}")
    for g in range(30, 301):
        check(residue(c, g) == g % 15, f"gap {g} must leave exactly g mod 15 in {{30,45}}")

    # 3. Structure of the measured studio catalog {60, 75, 120}.
    studio = shape((60, 75, 120))
    check(studio.gcd == 15, "gcd({60,75,120}) must be 15")
    check(studio.base == (4, 5, 8), "base must be {4,5,8}")
    check(studio.apery_minutes == (0, 75, 150, 225), "Apery minutes must be (0,75,150,225)")
    check(studio.frobenius_units == 11, "F({4,5,8}) must be 11")
    check(studio.conductor_minutes == 180, "conductor must be 180 minutes")
    check(len(dead_gaps((60, 75, 120), 15, 240)) == 45, "45 dead gap lengths in [15,240]")
    check(all(g < 60 for g in dead_gaps((60, 75, 120), 15, 240)), "every dead length is below min(C)")
    check(residue_ceiling((60, 75, 120), 15, 240) == 59, "residue ceiling must be 59")

    # 3b. The dead count is settled by min(C) alone; the mass is the signal.
    for low, high in ((0, 120), (15, 59), (59, 60), (100, 100), (15, 240)):
        enumerated = len(dead_gaps((60, 75, 120), low, high))
        check(
            dead_span((60, 75, 120), low, high) == enumerated,
            f"dead_span must match enumeration on [{low}, {high}]",
        )
    for other in ((60,), (60, 61), (60, 90, 120), (60, 75)):
        check(dead_span(other, 15, 240) == 45, f"dead_span({other}) must be 45: min(C) settles it")
    check(
        phantom_mass((60,), 15, 240) != phantom_mass((60, 75, 120), 15, 240),
        "phantom_mass must separate two catalogs that share min(C)",
    )

    # 4. The collapse theorem: adding gcd(C) reaches g mod gcd for every gap.
    verify_collapse((60, 75, 120), 1440)
    checks += 1
    verify_collapse((30, 45), 600)
    checks += 1
    check(shape((15, 60, 75, 120)).collapsed, "+15 must collapse the Apery set")
    check(shape((15, 60, 75, 120)).conductor_minutes == 0, "collapsed conductor must be 0")

    # 5. A lower gcd is not a better result: +20 lowers the floor and loses anyway.
    day = (50, 35, 20, 110, 25, 45, 70, 15)
    plus15 = measure((60, 75, 120), day, 15)
    plus20 = measure((60, 75, 120), day, 20)
    plus30 = measure((60, 75, 120), day, 30)
    check(plus20.gcd_after == 5 and plus20.gcd_after < plus15.gcd_after, "+20 must lower the gcd to 5")
    check(plus20.dead_lengths > plus15.dead_lengths, "+20 must leave more dead lengths than +15")
    check(plus20.residue_ceiling > plus15.residue_ceiling, "+20 ceiling (19) must exceed +15 ceiling (14)")
    check(dominates(plus15, plus20), "+15 must dominate +20 on every axis")
    check(dominates(plus15, plus30), "+15 must dominate +30 on every axis")

    # 6. Day accounting on the declared benchmark day (370 free minutes).
    check(actual_residue((60, 75, 120), day) == 235, "benchmark actual residue must be 235")
    check(structural_floor((60, 75, 120), day) == 10, "benchmark floor must be 10")
    check(recoverable_minutes((60, 75, 120), day) == 225, "benchmark recoverable must be 225")
    check(actual_residue((15, 60, 75, 120), day) == 40, "collapsed actual residue must be 40")
    check(recoverable_minutes((15, 60, 75, 120), day) == 30, "collapsed recoverable must be 30")
    for _ in range(30):
        gaps = tuple(rng.randint(0, 180) for _ in range(rng.randint(1, 6)))
        check(recoverable_minutes((60, 75, 120), gaps) >= 0, f"recoverable must be >= 0 for {gaps}")

    # 7. Feasibility and revenue are different questions.
    promo = [(30, 300), (45, 250)]
    amount, mix = revenue_max(promo, 50)
    check(amount == 300 and mix == (30,), "promo: revenue must choose 30, not 45")
    check(max_representable((30, 45), 50) == 45, "promo: feasibility still fills 45 of 50")

    # 8. Absorption is a rate, and an empty denominator is not a zero.
    citas = (
        Appointment(0, 60, ("chair",)),
        Appointment(60, 120, ("chair",)),
        Appointment(130, 190, ("chair",)),
    )
    check(zero_wait_slack(citas) == 0, "zero-wait slack must be 0 (the second transition is tight)")
    check(absorption_rate(citas, 10) == (1, 2), "absorption at eps=10 must be 1/2")
    check(absorption_rate(citas, 11) == (0, 2), "absorption at eps=11 must be 0/2")
    check(absorption_rate((Appointment(0, 60, ("chair",)),), 5) is None, "one appointment has no transition")
    check(epsilon_from_observations([]) is None, "no observations is not a zero delay")
    check(epsilon_from_observations([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 90) == 9, "p90 nearest-rank must be 9")

    # 9. Invalid input is rejected instead of silently rounded.
    for bad in ([30.0, 45], [0, 30], [], 30, [30, -15], [True, 30]):
        try:
            residue(bad, 50)  # type: ignore[arg-type]
        except InvalidInput:
            checks += 1
        else:
            failures.append(f"catalog {bad!r} should have been rejected")
    try:
        residue((30, 45), 50.5)  # type: ignore[arg-type]
    except InvalidInput:
        checks += 1
    else:
        failures.append("float gap should have been rejected")

    # 10. No floats anywhere in the public surface.
    check(isinstance(absorption_rate(citas, 10)[0], int), "absorption numerator must be an int")
    check(isinstance(zero_wait_slack(citas), int), "slack must be an int")
    check(absorption_rate(citas, 10) is not None, "absorption present")

    # 11. The sheets: an empty rate stays unpriced, and a fraction is refused, not rounded.
    with tempfile.TemporaryDirectory() as tmp:
        sheet = Path(tmp) / "menu.csv"
        sheet.write_text(
            "servicio,duracion_min,precio\n"
            "Sesion 60,60,600\n"
            "Sesion 75,75,\n"
            "Sesion 120,120,1200.00\n",
            encoding="utf-8",
        )
        menu = read_menu(sheet)
        check(menu.catalog == (60, 75, 120), "menu catalog must be the listed durations")
        check(menu.prices == ((60, 600), (120, 1200)), "only quoted rates enter the price map")
        check(menu.unpriced == (75,), "a blank rate is unpriced, never zero, never an average")
        check(75 not in menu.price_map, "the unpriced duration must carry no rate at all")
        bad = Path(tmp) / "bad.csv"
        bad.write_text("duracion_min,precio\n60,600.50\n", encoding="utf-8")
        try:
            read_menu(bad)
        except InvalidInput:
            checks += 1
        else:
            failures.append("a fractional price must be rejected, not rounded")

        agenda_sheet = Path(tmp) / "agenda.csv"
        agenda_sheet.write_text(
            "fecha,inicio,fin\n"
            "2026-11-02,09:00,10:00\n"
            "2026-11-02,10:40,11:00\n"
            "2026-11-03,10:00,11:00\n",
            encoding="utf-8",
        )
        agenda = read_agenda(agenda_sheet, "09:00", "12:00")
        check(agenda.days == ((0, 40, 60), (60, 60)), "appointments become per-day free spans")
        check(agenda.total_minutes == 220, "free minutes must be the declared day minus bookings")
        try:
            read_agenda(agenda_sheet)
        except InvalidInput:
            checks += 1
        else:
            failures.append("appointments without an opening window must be rejected")

    # 12. Compaction is bounded inside a day and never loses money or minutes.
    check(compact_minutes(studio.catalog, (day,)) == recoverable_minutes(studio.catalog, day),
          "one declared day must reproduce the old compaction bound")
    split = compact_minutes(studio.catalog, ((50,), (110,)))
    merged = recoverable_minutes(studio.catalog, (50, 110))
    check(split == 0, "two days of 50 and 110 minutes have nothing compactable inside them")
    check(merged > split, "merging days must inflate the bound, which is why it is not used")
    check(compact_revenue(((60, 600), (75, 750), (120, 1200)), ((50,), (110,)))[0] == 750,
          "one 75-minute sale is possible across the two separate days")
    for _ in range(200):
        agenda_days = tuple(
            tuple(rng.randint(0, 240) for _ in range(rng.randint(1, 5)))
            for _ in range(rng.randint(1, 3))
        )
        check(compact_minutes(studio.catalog, agenda_days) >= 0,
              f"compaction must never be negative for {agenda_days}")
        before, after = compact_revenue(((60, 600), (75, 750), (120, 1200)), agenda_days)
        check(after >= before, f"compaction must never lose money for {agenda_days}")

    # 13. The six real dialects: the receipt balances and a cancelled appointment frees its span.
    with tempfile.TemporaryDirectory() as tmp:
        es_mx = Path(tmp) / "menu.csv"
        es_mx.write_text(
            "Servicio;Duraci\u00f3n M\u00edn.;Precio\n"
            'P\u00e1del 60;60;"$1,200.00 MXN"\n'
            "P\u00e1del 90;90;N/A\n",
            encoding="utf-8-sig",
        )
        dialect = read_menu(es_mx)
        check(dialect.catalog == (60, 90), "a semicolon sheet with a BOM is the same menu")
        check(dialect.prices == ((60, 1200),), "a currency-formatted rate must parse to an integer")
        check(dialect.unpriced == (90,), "N/A is an absent rate, not a zero")
        check(
            dialect.receipt.rows_read == dialect.receipt.rows_active + dialect.receipt.rows_cancelled,
            "the menu receipt must balance",
        )

        cancels = Path(tmp) / "agenda.csv"
        cancels.write_text(
            "Fecha,Inicio,Fin,Estado\n"
            "2026-11-24,09:00,10:00,Confirmada\n"
            "2026-11-24,10:00,11:00,Cancelada\n"
            "2026-11-24,11:00 a.m.,12:00 p.m.,No-show\n",
            encoding="utf-8",
        )
        released = read_agenda(cancels, "09:00", "12:00")
        check(released.days == ((0, 120),), "cancelled and no-show rows must release their span")
        check(released.receipt.rows_cancelled == 2, "released rows must be counted, not dropped")
        check(
            released.receipt.rows_read
            == released.receipt.rows_active + released.receipt.rows_cancelled,
            "the agenda receipt must balance",
        )
        paper = Path(tmp) / "broken.csv"
        paper.write_text("Fecha,Inicio,Fin\n2026-11-24,12:00,11:00\n", encoding="utf-8")
        try:
            read_agenda(paper, "09:00", "20:00")
        except InvalidInput as error:
            checks += 1
            check("row 2" in str(error), "a corrupt row must be named by its line")
        else:
            failures.append("an inverted interval must be rejected, not absorbed")

    if failures:
        print(f"SELF-TEST FAILED: {len(failures)} of {checks} checks", file=sys.stderr)
        for item in failures[:20]:
            print(f"  - {item}", file=sys.stderr)
        return 2

    print(
        "SELF-TEST OK: "
        f"{checks} checks · brute-force agreement on 20 random catalogs · "
        "residue({30,45},50)==5 · collapse theorem verified over 0..1440 · "
        "dead count is min(C), not the catalog · "
        "feasibility != revenue · empty denominator is None · "
        "blank rate stays unpriced · compaction bounded per day, never negative · "
        "es-MX sheet reads, cancelled rows release their span"
    )
    return 0
