"""Day-level accounting: what a given multiset of free gaps is worth as capacity.

Three quantities, never added together and never mixed with a demand layer:

* ``actual_residue``    -- minutes lost if nobody touches the agenda as it stands.
* ``structural_floor``  -- residue of the *total* free time: an optimistic lower
                           bound obtained by assuming every gap can be made
                           contiguous (a maximum left-shift).
* ``recoverable_minutes = actual_residue - structural_floor`` -- minutes that pure
                           schedule compaction returns without selling one extra
                           appointment.

``residue`` is subadditive, so ``recoverable_minutes`` is never negative: a
negative value would be an instrument defect, not a property of the day.
"""

from __future__ import annotations

from typing import Iterable

from .revenue import revenue_max
from .semigroup import InvalidInput, catalog_key, dead_gaps, residue, residue_ceiling


def _gaps(gaps: Iterable[int]) -> tuple[int, ...]:
    values = []
    for g in gaps:
        if isinstance(g, bool) or not isinstance(g, int):
            raise InvalidInput(f"gap must be an exact int (no floats): {g!r}")
        if g < 0:
            raise InvalidInput(f"negative gap: {g}")
        values.append(g)
    if not values:
        raise InvalidInput("empty day: no gaps to account for")
    return tuple(values)


def actual_residue(catalog: Iterable[int], gaps: Iterable[int]) -> int:
    """Sum of per-gap residues: minutes lost if nobody moves the agenda."""
    key = catalog_key(catalog)
    return sum(residue(key, g) for g in _gaps(gaps))


def structural_floor(catalog: Iterable[int], gaps: Iterable[int]) -> int:
    """Residue of the total free time: the optimistic floor after a maximum left-shift."""
    key = catalog_key(catalog)
    return residue(key, sum(_gaps(gaps)))


def recoverable_minutes(catalog: Iterable[int], gaps: Iterable[int]) -> int:
    """``actual_residue - structural_floor``: minutes compaction returns for free."""
    key = catalog_key(catalog)
    values = _gaps(gaps)
    return actual_residue(key, values) - structural_floor(key, values)


def _days(days: Iterable[Iterable[int]]) -> tuple[tuple[int, ...], ...]:
    out = tuple(_gaps(day) for day in days)
    if not out:
        raise InvalidInput("empty agenda: no day to account for")
    return out


def compact_minutes(catalog: Iterable[int], days: Iterable[Iterable[int]]) -> int:
    """Minutes that resequencing inside each declared day returns, summed over days.

    Never computed across days: a free gap on Monday cannot absorb a free gap on
    Tuesday, so a bound that merges them is a bound for a business that does not
    exist. With one declared day this equals :func:`recoverable_minutes`.
    """
    key = catalog_key(catalog)
    return sum(
        actual_residue(key, day) - structural_floor(key, day) for day in _days(days)
    )


def compact_revenue(
    services: Iterable[tuple[int, int]],
    days: Iterable[Iterable[int]],
) -> tuple[int, int]:
    """``(as_it_stands, compacted)`` revenue, both exact integer knapsacks per day.

    ``as_it_stands`` fills every gap on its own; ``compacted`` fills the day as if
    its free time were contiguous. The difference is money that resequencing
    already-booked appointments returns without raising a single rate, and it is
    never negative because the knapsack is monotone in capacity.
    """
    cleaned = tuple(services)
    as_it_stands = sum(revenue_max(cleaned, g)[0] for day in _days(days) for g in day)
    compacted = sum(revenue_max(cleaned, sum(day))[0] for day in _days(days))
    return as_it_stands, compacted


def day_report(
    catalog: Iterable[int],
    gaps: Iterable[int],
    services: Iterable[tuple[int, int]] | None = None,
    days: Iterable[Iterable[int]] | None = None,
) -> dict[str, object]:
    """Everything measurable about one day of free gaps, as a JSON-ready dict.

    The revenue block is only present when prices are supplied: capacity and
    revenue are separate layers, and minutes gained do not become money unless
    the added duration is priced at a rate the customer will pay.
    """
    key = catalog_key(catalog)
    values = _gaps(gaps)
    total = sum(values)
    residue_total = actual_residue(key, values)
    floor = residue(key, total)
    low, high = min(values), max(values)
    report: dict[str, object] = {
        "catalog": list(key),
        "free_minutes": total,
        "usable_minutes": total - residue_total,
        "actual_residue": residue_total,
        "structural_floor": floor,
        "recoverable_minutes": residue_total - floor,
        "dead_gap_lengths": list(dead_gaps(key, low, high)),
        "dead_gap_lengths_below_minimum": len(dead_gaps(key, low, min(key) - 1))
        if low < min(key)
        else 0,
        "residue_ceiling": residue_ceiling(key, low, high),
        "per_gap_residue": [residue(key, g) for g in values],
    }
    # A rate quoted for a duration the menu does not sell is a candidate's
    # hypothetical price: it may price that candidate's gain, never today's revenue.
    priced = tuple((d, p) for d, p in (services or ()) if d in set(key)) if services else None
    if priced is not None:
        amount, mix = revenue_max(priced, total)
        report["revenue_max"] = amount
        report["revenue_mix"] = list(mix)
    declared = (values,) if days is None else _days(days)
    report["declared_days"] = len(declared)
    report["compact_recoverable_minutes"] = compact_minutes(key, declared)
    if priced is not None:
        as_it_stands, compacted = compact_revenue(priced, declared)
        report["compact_revenue_as_it_stands"] = as_it_stands
        report["compact_revenue"] = compacted
        report["compact_revenue_gain"] = compacted - as_it_stands
    return report
