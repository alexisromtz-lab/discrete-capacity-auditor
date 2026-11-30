"""Exact integer capacity audit for appointment businesses.

Zero dependencies, zero floats. Four independent layers, never summed:

* ``semigroup``  -- which minutes of a free gap are unsellable, exactly.
* ``revenue``    -- which mix of services earns the most inside a capacity.
* ``day``        -- what a whole day of fragmented gaps is worth.
* ``absorption`` -- how much delay the day survives before someone waits.
* ``design``     -- which single duration to add to the menu, measured.
"""

from .absorption import (
    Appointment,
    absorption_fraction,
    absorption_rate,
    chains,
    day_delta,
    epsilon_from_observations,
    relative_absorption,
    slacks,
    zero_wait_slack,
)
from .day import (
    actual_residue,
    compact_minutes,
    compact_revenue,
    day_report,
    recoverable_minutes,
    structural_floor,
)
from .design import (
    Candidate,
    collapse_duration,
    dominates,
    measure,
    rank,
    sweep,
    verify_collapse,
)
from .revenue import (
    clean_services,
    ranked,
    revenue_max,
    revenue_per_minute,
    revenue_table,
)
from .ingest import Agenda, Menu, clock, read_agenda, read_menu
from .report import render_html
from .semigroup import (
    DAY_MINUTES,
    InvalidInput,
    Shape,
    apery,
    catalog_key,
    dead_gaps,
    dead_span,
    max_representable,
    normalize,
    phantom_mass,
    residue,
    residue_ceiling,
    residues,
    shape,
    usable,
)

__all__ = [
    "DAY_MINUTES",
    "Agenda",
    "Appointment",
    "Candidate",
    "Menu",
    "InvalidInput",
    "Shape",
    "absorption_fraction",
    "absorption_rate",
    "actual_residue",
    "apery",
    "catalog_key",
    "chains",
    "clean_services",
    "clock",
    "collapse_duration",
    "compact_minutes",
    "compact_revenue",
    "day_delta",
    "day_report",
    "dead_gaps",
    "dead_span",
    "dominates",
    "epsilon_from_observations",
    "max_representable",
    "measure",
    "normalize",
    "phantom_mass",
    "rank",
    "ranked",
    "read_agenda",
    "read_menu",
    "recoverable_minutes",
    "relative_absorption",
    "render_html",
    "residue",
    "residue_ceiling",
    "residues",
    "revenue_max",
    "revenue_per_minute",
    "revenue_table",
    "shape",
    "slacks",
    "structural_floor",
    "sweep",
    "usable",
    "verify_collapse",
    "zero_wait_slack",
]

__version__ = "0.2.0"
