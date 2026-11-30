"""Command line entry point: JSON out, exact integers in, RC 0 / 1 / 2.

Exit codes
----------
0  the measurement was produced
1  the input was rejected (bad catalog, gap, service, sheet or percentile)
2  the self-test failed: the instrument itself is wrong, not the input

A malformed tariff sheet or agenda is a rejected *input* (RC 1), never a partial
audit: RC 2 is reserved for the instrument contradicting itself.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from . import (
    Appointment,
    InvalidInput,
    actual_residue,
    absorption_rate,
    catalog_key,
    collapse_duration,
    day_report,
    dead_gaps,
    measure,
    rank,
    residue,
    residue_ceiling,
    residues,
    revenue_max,
    shape,
    structural_floor,
)
from .ingest import Receipt, read_agenda, read_menu
from .report import render_html
from .semigroup import DAY_MINUTES


def _catalog(text: str) -> tuple[int, ...]:
    try:
        values = [int(part) for part in text.replace(" ", "").split(",") if part]
    except ValueError:
        raise InvalidInput(f"catalog is not a list of integers: {text!r}") from None
    return catalog_key(values)


def _ints(text: str) -> tuple[int, ...]:
    try:
        return tuple(int(part) for part in text.replace(" ", "").split(",") if part)
    except ValueError:
        raise InvalidInput(f"not a list of integers: {text!r}") from None


def _services(text: str) -> tuple[tuple[int, int], ...]:
    pairs = []
    for chunk in text.replace(" ", "").split(","):
        if not chunk:
            continue
        if ":" not in chunk:
            raise InvalidInput(f"service must be duration:price, got {chunk!r}")
        duration, price = chunk.split(":", 1)
        pairs.append((int(duration), int(price)))
    if not pairs:
        raise InvalidInput("no services declared")
    return tuple(pairs)


def _resolve_menu(
    args: argparse.Namespace,
) -> tuple[tuple[int, ...], tuple[tuple[int, int], ...], tuple[Receipt, ...]]:
    """Catalog and quoted prices, from a sheet and/or the manual flags.

    ``--catalog`` wins over the sheet for the durations, but may not add a
    duration the sheet does not list: two sources for one catalog diverge.
    An unpriced duration stays in the catalog and simply carries no rate, so the
    revenue layer never sees a number the sheet did not quote.

    ``--services`` merges over the sheet one rate at a time (the flag wins for the
    duration it names) and may quote a duration the menu does not sell yet: that is
    how a candidate gets a hypothetical price without being added to the catalog.
    """
    menu = read_menu(args.menu) if args.menu else None
    if args.catalog:
        catalog = _catalog(args.catalog)
        if menu is not None:
            extra = sorted(set(catalog) - set(menu.catalog))
            if extra:
                raise InvalidInput(
                    f"--catalog lists durations the menu does not: {extra}"
                )
    elif menu is not None:
        catalog = menu.catalog
    else:
        raise InvalidInput("declare --catalog or --menu: there is no catalog to audit")
    sheet = dict(menu.prices) if menu is not None else {}
    if args.services:
        sheet.update(dict(_services(args.services)))
    receipts = (menu.receipt,) if menu is not None and menu.receipt is not None else ()
    return catalog, tuple(sorted(sheet.items())), receipts


def _resolve_agenda(
    args: argparse.Namespace,
) -> tuple[tuple[int, ...], tuple[tuple[int, ...], ...], tuple[Receipt, ...]]:
    """Free gaps and their day grouping: one agenda, declared once."""
    if args.agenda and args.gaps:
        raise InvalidInput("declare --gaps or --agenda, not both: one agenda, one subject")
    if args.agenda:
        agenda = read_agenda(args.agenda, args.open_time, args.close_time)
        receipts = (agenda.receipt,) if agenda.receipt is not None else ()
        return agenda.gaps, agenda.days, receipts
    if args.gaps:
        gaps = _ints(args.gaps)
        return gaps, (gaps,), ()
    raise InvalidInput("declare --gaps or --agenda: there is no day to audit")


def _emit(payload: object) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="discrete-capacity-auditor",
        description="Exact integer capacity audit for appointment businesses.",
    )
    parser.add_argument("--self-test", action="store_true", help="run the internal falsifier suite")
    sub = parser.add_subparsers(dest="command")

    p_shape = sub.add_parser("shape", help="structural invariants of a catalog")
    p_shape.add_argument("--catalog", required=True)

    p_res = sub.add_parser("residue", help="unsellable minutes of one or more gaps")
    p_res.add_argument("--catalog", required=True)
    p_res.add_argument("--gaps", required=True)

    p_day = sub.add_parser("day", help="day-level accounting over a multiset of gaps")
    p_day.add_argument("--catalog", default=None)
    p_day.add_argument("--gaps", default=None)
    p_day.add_argument("--menu", default=None, help="tariff sheet (.csv/.json)")
    p_day.add_argument("--agenda", default=None, help="appointment or free-span sheet")
    p_day.add_argument("--open", dest="open_time", default=None, help="opening HH:MM or minutes")
    p_day.add_argument("--close", dest="close_time", default=None, help="closing HH:MM or minutes")
    p_day.add_argument("--services", default=None, help="duration:price pairs")

    p_rev = sub.add_parser("revenue", help="unbounded integer revenue knapsack")
    p_rev.add_argument("--services", required=True, help="duration:price pairs")
    p_rev.add_argument("--capacity", required=True, type=int)

    p_des = sub.add_parser("design", help="which single duration to add, measured")
    p_des.add_argument("--catalog", required=True)
    p_des.add_argument("--gaps", required=True)
    p_des.add_argument("--candidates", required=True)

    p_rep = sub.add_parser("report", help="one-page HTML audit (deterministic, no network)")
    p_rep.add_argument("--catalog", default=None)
    p_rep.add_argument("--gaps", default=None)
    p_rep.add_argument("--menu", default=None, help="tariff sheet (.csv/.json)")
    p_rep.add_argument("--agenda", default=None, help="appointment or free-span sheet")
    p_rep.add_argument("--open", dest="open_time", default=None, help="opening HH:MM or minutes")
    p_rep.add_argument("--close", dest="close_time", default=None, help="closing HH:MM or minutes")
    p_rep.add_argument("--services", default=None, help="duration:price pairs")
    p_rep.add_argument("--candidates", default="", help="durations a menu could add")
    p_rep.add_argument("--currency", default="MXN")
    p_rep.add_argument("--title", default="Auditoría de capacidad")
    p_rep.add_argument("--out", default=None, help="write to this path instead of stdout")

    p_abs = sub.add_parser("absorb", help="absorption of a delay, from appointment JSON")
    p_abs.add_argument("--appointments", required=True, help="path to a JSON list")
    p_abs.add_argument("--epsilon", required=True, type=int)
    p_abs.add_argument("--close", dest="close_time", type=int, default=0)

    sub.add_parser("selftest", help="same as --self-test")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.self_test or args.command == "selftest":
        from .selftest import run

        return run()

    if not args.command:
        parser.print_help()
        return 1

    try:
        if args.command == "shape":
            info = shape(_catalog(args.catalog))
            _emit(
                {
                    "catalog": list(info.catalog),
                    "gcd": info.gcd,
                    "base": list(info.base),
                    "minimum_block": info.minimum_block,
                    "apery_minutes": list(info.apery_minutes),
                    "frobenius_units": info.frobenius_units,
                    "conductor_minutes": info.conductor_minutes,
                    "collapsed": info.collapsed,
                }
            )
            return 0

        if args.command == "residue":
            key = _catalog(args.catalog)
            gaps = _ints(args.gaps)
            _emit(
                {
                    "catalog": list(key),
                    "gaps": list(gaps),
                    "residue": [residue(key, g) for g in gaps],
                    "usable": [g - residue(key, g) for g in gaps],
                    "table": list(residues(key, min(DAY_MINUTES, max(gaps)))),
                }
            )
            return 0

        if args.command == "day":
            catalog, prices, menu_receipts = _resolve_menu(args)
            gaps, days, agenda_receipts = _resolve_agenda(args)
            payload = day_report(catalog, gaps, prices or None, days)
            receipts = menu_receipts + agenda_receipts
            if receipts:
                payload["ingest"] = [receipt.as_dict() for receipt in receipts]
            _emit(payload)
            return 0

        if args.command == "revenue":
            amount, mix = revenue_max(_services(args.services), args.capacity)
            _emit(
                {
                    "capacity": args.capacity,
                    "services": [list(s) for s in _services(args.services)],
                    "revenue_max": amount,
                    "mix": list(mix),
                }
            )
            return 0

        if args.command == "design":
            key = _catalog(args.catalog)
            gaps = _ints(args.gaps)
            candidates = [measure(key, gaps, c) for c in _ints(args.candidates) if c not in key]
            ordered = rank(candidates)
            _emit(
                {
                    "catalog": list(key),
                    "gcd": shape(key).gcd,
                    "collapse_duration": collapse_duration(key),
                    "free_minutes": sum(gaps),
                    "candidates": [c.as_dict() for c in ordered],
                }
            )
            return 0

        if args.command == "report":
            catalog, prices, menu_receipts = _resolve_menu(args)
            gaps, days, agenda_receipts = _resolve_agenda(args)
            receipts = menu_receipts + agenda_receipts
            page = render_html(
                catalog,
                gaps,
                prices or None,
                _ints(args.candidates) if args.candidates else (),
                currency=args.currency,
                title=args.title,
                days=days,
                ingest=receipts,
            )
            if args.out:
                with open(args.out, "w", encoding="utf-8") as handle:
                    handle.write(page)
                summary: dict[str, object] = {"out": args.out, "bytes": len(page.encode("utf-8"))}
                if receipts:
                    summary["ingest"] = [receipt.as_dict() for receipt in receipts]
                _emit(summary)
            else:
                sys.stdout.write(page)
            return 0

        if args.command == "absorb":
            with open(args.appointments, encoding="utf-8") as handle:
                raw = json.load(handle)
            citas = tuple(
                Appointment(int(item["start"]), int(item["end"]), tuple(item.get("resources", ())))
                for item in raw
            )
            rate = absorption_rate(citas, args.epsilon)
            _emit(
                {
                    "appointments": len(citas),
                    "epsilon": args.epsilon,
                    "absorption": (
                        {"absorbing": rate[0], "total": rate[1]} if rate is not None else None
                    ),
                    "absorbs_every_transition": rate is not None and rate[0] == rate[1],
                    "day_delta": (
                        args.close_time - max(c.end for c in citas)
                        if citas and args.close_time
                        else None
                    ),
                }
            )
            return 0

        raise InvalidInput(f"unknown command: {args.command}")
    except InvalidInput as error:
        print(f"invalid input: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
