"""Shock absorption: how much delay a day can take before someone waits.

A single "average slack" number hides the days that collapse, so the instrument
publishes the *rate* instead: the fraction of consecutive transitions whose slack
still covers a delay of ``epsilon`` minutes. Slacks are measured per resource
(POR RECURSO); crossing several resources with preparation times is job-shop
scheduling and is reported as not measured rather than estimated.
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Iterable, Mapping, Sequence

from .semigroup import InvalidInput, _require_int


@dataclass(frozen=True)
class Appointment:
    """An appointment ``[start, end)`` in whole minutes plus the resources it holds."""

    start: int
    end: int
    resources: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_int(self.start, "start")
        _require_int(self.end, "end")
        if self.start < 0:
            raise InvalidInput(f"negative start: {self.start}")
        if self.end <= self.start:
            raise InvalidInput(f"empty or inverted appointment: [{self.start}, {self.end})")
        if not isinstance(self.resources, tuple):
            raise InvalidInput("resources must be a tuple of identifiers")
        if any(not isinstance(r, str) for r in self.resources):
            raise InvalidInput("resource identifiers must be strings")

    @property
    def duration(self) -> int:
        return self.end - self.start


def chains(citas: Sequence[Appointment]) -> dict[str, list[Appointment]]:
    """Group appointments by resource, each chain sorted by start time."""
    by_resource: dict[str, list[Appointment]] = {}
    for cita in citas:
        if not isinstance(cita, Appointment):
            raise InvalidInput(f"expected Appointment, got {type(cita).__name__}")
        for resource in cita.resources:
            by_resource.setdefault(resource, []).append(cita)
    for chain in by_resource.values():
        chain.sort(key=lambda c: (c.start, c.end))
    return by_resource


def _lag(lags: Mapping[str, int] | None, resource: str) -> int:
    if not lags or resource not in lags:
        return 0
    return _require_int(lags[resource], f"lag[{resource}]")


def slacks(
    citas: Sequence[Appointment], lags: Mapping[str, int] | None = None
) -> tuple[tuple[str, int], ...]:
    """Slack of every consecutive transition within a resource: ``(resource, minutes)``.

    A negative slack means the day is already broken: two appointments overlap or
    the declared preparation time does not fit. It is published, never clamped.
    """
    out: list[tuple[str, int]] = []
    for resource, chain in sorted(chains(citas).items()):
        lag = _lag(lags, resource)
        for before, after in zip(chain, chain[1:]):
            out.append((resource, after.start - before.end - lag))
    return tuple(out)


def zero_wait_slack(
    citas: Sequence[Appointment], lags: Mapping[str, int] | None = None
) -> int | None:
    """Largest delay absorbed with nobody waiting: the minimum slack.

    ``None`` when the day has no transitions: an empty denominator is a state of
    the computation, not a zero of the day.
    """
    values = slacks(citas, lags)
    if not values:
        return None
    return min(minutes for _, minutes in values)


def absorption_rate(
    citas: Sequence[Appointment],
    epsilon: int,
    lags: Mapping[str, int] | None = None,
) -> tuple[int, int] | None:
    """``(absorbing, total)`` transitions with slack ``>= epsilon``, as an exact fraction.

    ``None`` when there are no transitions. Never return ``0`` for an empty
    denominator: that would read as a measured collapse.
    """
    _require_int(epsilon, "epsilon")
    values = slacks(citas, lags)
    if not values:
        return None
    return (sum(1 for _, minutes in values if minutes >= epsilon), len(values))


def absorption_fraction(
    citas: Sequence[Appointment],
    epsilon: int,
    lags: Mapping[str, int] | None = None,
) -> Fraction | None:
    """The same rate as an exact ``Fraction``; ``None`` for an empty denominator."""
    rate = absorption_rate(citas, epsilon, lags)
    if rate is None:
        return None
    absorbing, total = rate
    return Fraction(absorbing, total)


def day_delta(citas: Sequence[Appointment], close_time: int) -> int | None:
    """Minutes between the last departure and closing time: room for a global shift."""
    _require_int(close_time, "close_time")
    if not citas:
        return None
    return close_time - max(cita.end for cita in citas)


def relative_absorption(
    citas: Sequence[Appointment],
    close_time: int,
    lags: Mapping[str, int] | None = None,
) -> dict[str, Fraction]:
    """``alpha*`` per resource: ``(close_time - last_end) / occupied_minutes``.

    Dimensionless and exact. A resource with no occupied minutes is skipped:
    dividing by zero is not a slack of zero. Crossing resources stays not measured.
    """
    _require_int(close_time, "close_time")
    out: dict[str, Fraction] = {}
    for resource, chain in sorted(chains(citas).items()):
        occupied = sum(cita.duration for cita in chain)
        if occupied <= 0:
            continue
        out[resource] = Fraction(close_time - chain[-1].end, occupied)
    return out


def epsilon_from_observations(delays: Iterable[int], percentile: int = 90) -> int | None:
    """Nearest-rank integer percentile of observed delays; ``None`` when nothing was observed.

    Zero observations is not a zero delay: it is a measurement that has not happened.
    """
    values = sorted(_require_int(d, "delay") for d in delays)
    if not values:
        return None
    _require_int(percentile, "percentile")
    if not 0 < percentile <= 100:
        raise InvalidInput(f"percentile outside 1..100: {percentile}")
    rank = -(-percentile * len(values) // 100)  # ceil, integer only
    return values[rank - 1]
