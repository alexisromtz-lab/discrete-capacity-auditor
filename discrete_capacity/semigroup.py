"""Exact arithmetic over the numerical semigroup induced by a service catalog.

A catalog ``C`` of integer durations (minutes) generates

    S(C) = { sum_i k_i c_i : k_i >= 0 }

The unsellable residue of a free gap ``g`` is

    r(g, C) = g - max{ s in S(C) : s <= g }

Writing ``d = gcd(C)`` and ``B = C / d`` the residue decomposes as

    r(g, C) = (g mod d) + d * (n - w(n)),        n = g // d

where ``w(n) = max{ s in S(B) : s <= n }`` is read off the Apery set of ``B`` with
respect to ``m = min(B)``. The quotient is resolved in ``O(|B|)`` integer
operations per gap, with no precomputed table.

Consequence worth naming: ``r(g, C) >= g mod d`` always, with equality for every
``g`` if and only if ``d`` itself is in the catalog. Adding a service of duration
``d`` is therefore the only single addition that reaches the floor.
"""

from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Iterable

DAY_MINUTES = 1440


class InvalidInput(ValueError):
    """The catalog, gap or service does not admit an exact computation."""


def _require_int(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidInput(f"{name} must be an exact int (no floats): {value!r}")
    return value


def catalog_key(catalog: Iterable[int]) -> tuple[int, ...]:
    """Validate a catalog and return it as a sorted tuple of distinct positive ints."""
    if isinstance(catalog, (int, str, bytes)):
        raise InvalidInput(
            f"catalog must be a collection of durations, not {type(catalog).__name__}"
        )
    durations = [_require_int(c, "catalog duration") for c in catalog]
    if not durations:
        raise InvalidInput("empty catalog: no durations means no semigroup")
    if any(c <= 0 for c in durations):
        raise InvalidInput(f"non-positive duration in catalog: {sorted(durations)}")
    return tuple(sorted(set(durations)))


@lru_cache(maxsize=None)
def normalize(catalog: tuple[int, ...]) -> tuple[int, tuple[int, ...]]:
    """Return ``(gcd, sorted catalog / gcd)``; ``gcd == 1`` makes the Apery set finite."""
    d = 0
    for c in catalog:
        d = math.gcd(d, c)
    return d, tuple(c // d for c in catalog)


@lru_cache(maxsize=None)
def apery(base: tuple[int, ...]) -> tuple[int, ...]:
    """Apery set of ``S(base)`` w.r.t. ``m = min(base)``: ``w[i]`` = least ``s = i (mod m)``.

    Dijkstra over the residue classes of ``m``: edges ``+c`` with weight ``c``.
    Requires ``gcd(base) == 1``, which :func:`normalize` already guarantees.
    """
    m = base[0]
    best: list[int | None] = [None] * m
    best[0] = 0
    queue: list[tuple[int, int]] = [(0, 0)]
    while queue:
        dist, r = heapq.heappop(queue)
        current = best[r]
        if current is not None and dist > current:
            continue
        for c in base:
            nr = (r + c) % m
            nd = dist + c
            target = best[nr]
            if target is None or nd < target:
                best[nr] = nd
                heapq.heappush(queue, (nd, nr))
    missing = [i for i, x in enumerate(best) if x is None]
    if missing:
        raise InvalidInput(
            f"incomplete Apery set at residues {missing[:5]}: gcd(base) != 1 (base={base})"
        )
    return tuple(int(x) for x in best)  # type: ignore[arg-type]


@dataclass(frozen=True)
class Shape:
    """Structural invariants of one catalog. All fields are integer exact."""

    catalog: tuple[int, ...]
    gcd: int
    base: tuple[int, ...]
    minimum_block: int
    apery_units: tuple[int, ...]
    apery_minutes: tuple[int, ...]
    frobenius_units: int
    conductor_minutes: int

    @property
    def collapsed(self) -> bool:
        """True when every gap already attains ``g mod gcd``: no structural dead zone."""
        return self.conductor_minutes == 0


def shape(catalog: Iterable[int]) -> Shape:
    """Structural invariants: gcd, normalized base, Apery set, Frobenius, conductor."""
    key = catalog_key(catalog)
    d, base = normalize(key)
    units = apery(base)
    m = base[0]
    frobenius = max(units) - m
    return Shape(
        catalog=key,
        gcd=d,
        base=base,
        minimum_block=d * m,
        apery_units=units,
        apery_minutes=tuple(d * w for w in units),
        frobenius_units=frobenius,
        conductor_minutes=(frobenius + 1) * d,
    )


def max_representable(catalog: Iterable[int], gap: int) -> int:
    """Largest sum of catalog durations that does not exceed ``gap`` (``0`` always counts)."""
    _require_int(gap, "gap")
    if gap < 0:
        raise InvalidInput(f"negative gap: {gap}")
    d, base = normalize(catalog_key(catalog))
    units = apery(base)
    m = base[0]
    n = gap // d
    best = 0
    for w in units:
        if w <= n:
            s = w + m * ((n - w) // m)
            if s > best:
                best = s
    return d * best


def residue(catalog: Iterable[int], gap: int) -> int:
    """Minutes of ``gap`` that no multiset of catalog durations can fill.

    With ``catalog = (30, 45)`` and ``gap = 50`` the residue is ``5`` (a 45 fits),
    not ``20``.
    """
    _require_int(gap, "gap")
    if gap < 0:
        raise InvalidInput(f"negative gap: {gap}")
    d, base = normalize(catalog_key(catalog))
    units = apery(base)
    m = base[0]
    n, remainder = divmod(gap, d)
    best = 0
    for w in units:
        if w <= n:
            s = w + m * ((n - w) // m)
            if s > best:
                best = s
    return remainder + d * (n - best)


def usable(catalog: Iterable[int], gap: int) -> int:
    """Minutes of ``gap`` that some multiset of catalog durations fills exactly."""
    return gap - residue(catalog, gap)


def residues(catalog: Iterable[int], upto: int = DAY_MINUTES) -> tuple[int, ...]:
    """Residue of every gap ``0..upto``. A convenience shortcut, not a required table."""
    _require_int(upto, "upto")
    if upto < 0:
        raise InvalidInput(f"negative upto: {upto}")
    key = catalog_key(catalog)
    return tuple(residue(key, g) for g in range(upto + 1))


def dead_gaps(catalog: Iterable[int], low: int = 0, high: int = DAY_MINUTES) -> tuple[int, ...]:
    """Gap lengths in ``[low, high]`` that are 100% unsellable: not one service fits."""
    _require_int(low, "low")
    _require_int(high, "high")
    if low < 0 or high < low:
        raise InvalidInput(f"invalid range [{low}, {high}]")
    key = catalog_key(catalog)
    return tuple(g for g in range(low, high + 1) if residue(key, g) == g)


def dead_span(catalog: Iterable[int], low: int = 0, high: int = DAY_MINUTES) -> int:
    """Count of gap lengths in ``[low, high]`` that are 100% unsellable, in closed form.

    A gap admits no service at all exactly when it is shorter than the shortest
    service, so the dead set is the initial segment ``[low, min(C) - 1]``:

        dead_span(C, low, high) = max(0, min(min(C), high + 1) - low)

    The identity is worth naming because it bounds what the count can mean: it is
    a function of ``min(C)`` and of the window, never of the rest of the catalog.
    Two menus that share their shortest service have the same dead count and can
    still lose very different numbers of minutes; that difference is
    :func:`phantom_mass`, not this.
    """
    _require_int(low, "low")
    _require_int(high, "high")
    if low < 0 or high < low:
        raise InvalidInput(f"invalid range [{low}, {high}]")
    key = catalog_key(catalog)
    return max(0, min(key[0], high + 1) - low)


def phantom_mass(catalog: Iterable[int], low: int = 0, high: int = DAY_MINUTES) -> int:
    """Unsellable minutes summed over every gap length in ``[low, high]``.

    This is the catalog-sensitive half of the same picture: the dead count is
    settled by ``min(C)`` alone, while the mass accumulates the minutes that
    survive *below the next service* and therefore depends on the whole Apery set.
    """
    _require_int(low, "low")
    _require_int(high, "high")
    if low < 0 or high < low:
        raise InvalidInput(f"invalid range [{low}, {high}]")
    key = catalog_key(catalog)
    return sum(residue(key, g) for g in range(low, high + 1))


def residue_ceiling(catalog: Iterable[int], low: int = 0, high: int = DAY_MINUTES) -> int:
    """Largest residue found in ``[low, high]``: the worst single gap of that range."""
    _require_int(low, "low")
    _require_int(high, "high")
    if low < 0 or high < low:
        raise InvalidInput(f"invalid range [{low}, {high}]")
    key = catalog_key(catalog)
    return max(residue(key, g) for g in range(low, high + 1))
