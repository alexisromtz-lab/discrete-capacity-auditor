"""Unbounded integer knapsack of revenue, deliberately separate from feasibility.

Feasibility answers *how many minutes can be filled*; revenue answers *which mix
makes the most money*. They disagree as soon as one duration is priced out of line
(a discounted 45-minute service can earn less than a 30-minute one), so the two
tables are never merged and never substituted for each other.
"""

from __future__ import annotations

from typing import Iterable, Sequence

from .semigroup import DAY_MINUTES, InvalidInput, _require_int


def clean_services(services: Iterable[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    """Validate ``(duration, price)`` pairs; both must be exact non-negative-free ints."""
    cleaned: list[tuple[int, int]] = []
    for pair in services:
        try:
            duration, price = pair
        except (TypeError, ValueError):
            raise InvalidInput(f"malformed service: {pair!r}") from None
        _require_int(duration, "service duration")
        _require_int(price, "service price")
        if duration <= 0:
            raise InvalidInput(f"non-positive service duration: {duration}")
        if price < 0:
            raise InvalidInput(f"negative service price: {price}")
        cleaned.append((duration, price))
    if not cleaned:
        raise InvalidInput("no services: there is no revenue to maximise")
    return tuple(sorted(set(cleaned)))


def _dp(
    services: tuple[tuple[int, int], ...], upto: int
) -> tuple[list[int], list[int | None]]:
    """``rho[g]`` = best revenue with total duration <= g; ``chosen[g]`` = last service used."""
    rho = [0] * (upto + 1)
    chosen: list[int | None] = [None] * (upto + 1)
    for g in range(1, upto + 1):
        best = rho[g - 1]  # carry the previous cell: monotone, never worse
        pick: int | None = None
        for duration, price in services:
            if duration <= g:
                candidate = rho[g - duration] + price
                if candidate > best:
                    best = candidate
                    pick = duration
        rho[g] = best
        chosen[g] = pick
    return rho, chosen


def revenue_table(services: Iterable[tuple[int, int]], upto: int = DAY_MINUTES) -> tuple[int, ...]:
    """``rho(g)`` for every ``0..upto``: a table for revenue, not a feasibility table."""
    _require_int(upto, "upto")
    if upto < 0:
        raise InvalidInput(f"negative upto: {upto}")
    rho, _ = _dp(clean_services(services), upto)
    return tuple(rho)


def revenue_max(
    services: Iterable[tuple[int, int]], capacity: int
) -> tuple[int, tuple[int, ...]]:
    """Best revenue for ``capacity`` minutes and one multiset of durations attaining it."""
    _require_int(capacity, "capacity")
    if capacity < 0:
        raise InvalidInput(f"negative capacity: {capacity}")
    cleaned = clean_services(services)
    price_of = dict(cleaned)
    rho, chosen = _dp(cleaned, capacity)
    remaining = capacity
    used: list[int] = []
    while remaining > 0:
        pick = chosen[remaining]
        if pick is None:
            remaining -= 1
            continue
        used.append(pick)
        remaining -= pick
    used.sort(reverse=True)
    assert sum(price_of[d] for d in used) == rho[capacity]
    return rho[capacity], tuple(used)


def revenue_per_minute(price: int, duration: int) -> tuple[int, int]:
    """Exact rate as a reduced fraction ``(numerator, denominator)``; no floats."""
    _require_int(price, "price")
    _require_int(duration, "duration")
    if duration <= 0:
        raise InvalidInput(f"non-positive duration: {duration}")
    from math import gcd

    g = gcd(price, duration) or 1
    return price // g, duration // g


def ranked(services: Iterable[tuple[int, int]]) -> Sequence[tuple[int, int, tuple[int, int]]]:
    """``(duration, price, rate)`` sorted by exact rate descending, duration breaking ties."""
    from functools import cmp_to_key

    cleaned = clean_services(services)

    def compare(left: tuple[int, int], right: tuple[int, int]) -> int:
        # price_a / dur_a vs price_b / dur_b, cross-multiplied: no division, no floats
        lhs = left[1] * right[0]
        rhs = right[1] * left[0]
        if lhs != rhs:
            return -1 if lhs > rhs else 1
        return -1 if left[0] < right[0] else (1 if left[0] > right[0] else 0)

    ordered = sorted(cleaned, key=cmp_to_key(compare))
    return tuple((d, p, revenue_per_minute(p, d)) for d, p in ordered)
