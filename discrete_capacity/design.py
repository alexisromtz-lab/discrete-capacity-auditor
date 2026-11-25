"""Catalog design: which single service removes the most phantom capacity.

The instrument answers one question a menu owner can act on: given the durations I
already sell, which *one* duration should I add, and what does it change?

Two regimes, both measurable, neither one a guarantee:

* Adding ``d = gcd(C)`` is the **only** single addition that reaches the modular
  floor ``r(g) = g mod d`` for every gap, because it puts ``1`` into the
  normalised catalog and collapses the Apery set to ``{0}``.
* Adding any other duration ``c`` that lowers the gcd (``d' = gcd(d, c) < d``)
  lowers the *floor* but not necessarily the *achieved* residue: the Apery set of
  the new normalised catalog can carry large weights, so the structural dead zone
  may grow. A lower bound is not a result.

Every candidate is therefore evaluated on the same day, and only measured values
are compared.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Sequence

from .semigroup import (
    InvalidInput,
    Shape,
    catalog_key,
    dead_gaps,
    residue,
    residue_ceiling,
    shape,
)


@dataclass(frozen=True)
class Candidate:
    """One hypothetical added duration, measured against the same reference day."""

    duration: int
    gcd_after: int
    conductor_minutes: int
    dead_lengths: int
    residue_ceiling: int
    usable_minutes: int
    collapse: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "duration": self.duration,
            "gcd_after": self.gcd_after,
            "conductor_minutes": self.conductor_minutes,
            "dead_lengths": self.dead_lengths,
            "residue_ceiling": self.residue_ceiling,
            "usable_minutes": self.usable_minutes,
            "collapse": self.collapse,
        }


def collapse_duration(catalog: Iterable[int]) -> int:
    """The duration whose addition collapses the Apery set: ``gcd(C)``."""
    return shape(catalog).gcd


def measure(catalog: Iterable[int], gaps: Iterable[int], duration: int) -> Candidate:
    """Measure one candidate addition on a declared multiset of free gaps."""
    base = catalog_key(catalog)
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        raise InvalidInput(f"candidate duration must be a positive int: {duration!r}")
    extended = catalog_key(base + (duration,))
    values = tuple(gaps)
    if not values:
        raise InvalidInput("empty day: no gaps to measure against")
    if duration in base:
        raise InvalidInput(f"duration {duration} is already in the catalog")
    info = shape(extended)
    low, high = min(values), max(values)
    return Candidate(
        duration=duration,
        gcd_after=info.gcd,
        conductor_minutes=info.conductor_minutes,
        dead_lengths=len(dead_gaps(extended, low, high)),
        residue_ceiling=residue_ceiling(extended, low, high),
        usable_minutes=sum(g - residue(extended, g) for g in values),
        collapse=info.collapsed,
    )


def sweep(
    catalog: Iterable[int],
    gaps: Iterable[int],
    candidates: Sequence[int],
) -> tuple[Candidate, ...]:
    """Measure several candidates; the caller decides which one wins."""
    base = catalog_key(catalog)
    values = tuple(gaps)
    return tuple(measure(base, values, c) for c in candidates if c not in base)


def rank(candidates: Iterable[Candidate]) -> tuple[Candidate, ...]:
    """Sort by usable minutes, then fewer dead lengths, then lower ceiling, then duration."""
    return tuple(
        sorted(
            candidates,
            key=lambda c: (-c.usable_minutes, c.dead_lengths, c.residue_ceiling, c.duration),
        )
    )


def dominates(better: Candidate, worse: Candidate) -> bool:
    """True when ``better`` is at least as good on every axis and strictly better on one."""
    axes = (
        (better.usable_minutes, worse.usable_minutes, True),   # more is better
        (better.dead_lengths, worse.dead_lengths, False),      # fewer is better
        (better.residue_ceiling, worse.residue_ceiling, False),
    )
    at_least = all(a >= b if higher else a <= b for a, b, higher in axes)
    strictly = any(a != b for a, b, _ in axes)
    return at_least and strictly


def verify_collapse(catalog: Iterable[int], upto: int = 1440) -> Shape:
    """Raise unless adding ``gcd(C)`` reproduces ``r(g) = g mod gcd`` over ``0..upto``."""
    base = catalog_key(catalog)
    info = shape(base)
    extended = catalog_key(base + (info.gcd,))
    for g in range(upto + 1):
        got = residue(extended, g)
        if got != g % info.gcd:
            raise AssertionError(
                f"collapse theorem broken at gap {g}: got {got}, expected {g % info.gcd}"
            )
    return shape(extended)
