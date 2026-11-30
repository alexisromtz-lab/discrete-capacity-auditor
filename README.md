# discrete-capacity-auditor

Exact integer auditing of free time in appointment businesses.

Booking platforms report utilisation as `booked_minutes / total_minutes`. That
denominator is wrong for a service business, because free time is not a
continuous fluid: it is quantised by the **service catalog**. A gap of 50 minutes
is not 50 usable minutes when the shortest service is 45 and the next is 60.

This package measures that difference exactly, in integers, with no dependencies
and no floating point.

```
pip install .        # Python >= 3.11, zero runtime dependencies
discrete-capacity-auditor --self-test
```

## 1. The model

A catalog `C` of integer durations (minutes) generates the numerical semigroup

```
S(C) = { sum_i k_i c_i : k_i >= 0 }
```

The **residue** of a free gap `g` is the part of `g` that no multiset of catalog
durations can fill:

```
r(g, C) = g - max{ s in S(C) : s <= g }
```

With `C = {30, 45}` and `g = 50`: a 45-minute service fits, so `r = 5`, not 20.

### Computation: gcd first

Write `d = gcd(C)` and `B = C / d`. Then

```
r(g, C) = (g mod d) + d * (n - w(n)),      n = g // d
w(n)    = max{ s in S(B) : s <= n }
```

`w(n)` is read from the **Apéry set** of `B` with respect to `m = min(B)`, i.e.
the least element of `S(B)` in each residue class modulo `m`. The Apery set has
`m` entries and is built once by Dijkstra over residue classes; afterwards each
gap costs `O(|B|)` integer operations. No 1441-entry table is required
(`residues()` exists as a convenience, not as an obligation).

### The collapse theorem

`r(g, C) >= g mod d` for every `g`, and the bound is attained for every `g` **iff**
`d` itself belongs to the catalog. Adding a service of duration `gcd(C)` puts `1`
into the normalised catalog, the Apery set becomes `{0}`, and the conductor
drops to zero. That is the only single addition with this property — and it is a
statement about *minutes*, not about *money* (see §3).

## 2. Worked example: a studio catalog

Catalog under test: a booking worker for a pilates-style studio declares
60-, 75- and 120-minute slots over 11 weekly schedule rows (seed fixture of the
product, not client data). `C = {60, 75, 120}`, `d = 15`, normalised base
`{4, 5, 8}`.

Measured with this package:

| quantity | value |
|---|---|
| Apery set (minutes) | `(0, 75, 150, 225)` |
| Frobenius number of `{4,5,8}` | `11` |
| conductor | `180` minutes |
| gap lengths in `[15, 240]` that are 100% unsellable | `45` |
| largest residue found in `[15, 240]` | `59` |

Every one of those 45 dead lengths is **below `min(C) = 60`**. That is the
source: the minimum service block, not the Frobenius number. Frobenius shows up
elsewhere — as a *residue ceiling* of 59 minutes before the conductor, and as the
exact identity `r(g) = g mod 15` from 180 minutes onward. With only 60-minute
blocks available, any gap of at least 60 sells *something*; the catalog's cost is
the 59 minutes it cannot fill, not a total dead zone above 60.

The count says even less than that, and the instrument now says so out loud: a
gap is 100% unsellable exactly when it is shorter than the shortest service, so
`dead_span(C, low, high) = max(0, min(min(C), high + 1) - low)` — here
`45 = 60 - 15`, a function of `min(C)` and of the window, never of the rest of the
catalog. `(60,)` and `(60, 75, 120)` have the same 45 dead lengths. What
separates them is `phantom_mass`, the unsellable minutes summed over the window.
The count is an identity; the mass is the measurement, and only the mass may be
quoted as a finding about a menu.

## 3. Catalog design, measured (not asserted)

Reference day: eight fragmented gaps, `(50, 35, 20, 110, 25, 45, 70, 15)`, 370
free minutes. **Declared fixture, not an observation** — no agenda data was used.

| catalog | gcd | Apery (min) | F | conductor | dead lengths in [15,240] | residue ceiling | usable / 370 | actual residue | structural floor | recoverable |
|---|---|---|---|---|---|---|---|---|---|---|
| `60,75,120` | 15 | (0, 75, 150, 225) | 11 | 180 | 45 | 59 | **135** | 235 | 10 | 225 |
| `+15 = d` | 15 | (0,) | -1 | 0 | **0** | **14** | **330** | 40 | 10 | 30 |
| `+20` | 5 | (0, 225, 150, 75) | 41 | 210 | 5 | 19 | 300 | 70 | 0 | 70 |
| `+30` | 15 | (0, 75) | 3 | 60 | 15 | 29 | 255 | 115 | 10 | 105 |
| `+45` | 15 | (0, 60, 75) | 2 | 45 | 30 | 44 | 255 | 115 | 10 | 105 |

Two results worth naming, because the second one is where intuition fails:

1. **Adding `d` dominates.** `+15` leaves zero dead lengths and caps the residue
   at 14; usable time goes from 135/370 (36.5%) to 330/370 (89.2%). It beats
   `+30` and `+45` on every axis, and `+15 + 45` is identical to `+15`.

2. **A lower gcd is not a better result.** Adding 20 minutes lowers the gcd to 5,
   so the *floor* `g mod 5` is lower than `g mod 15`. The floor is not attained:
   the Apery set of `{4,12,15,24}` is `(0, 45, 30, 15)` with Frobenius 41 and a
   conductor of 210 minutes. Measured outcome: 5 dead lengths, ceiling 19, usable
   300/370 — strictly worse than `+15` on all three axes. Lowering the gcd
   reduces a bound; it does not reduce the residue.

### Capacity is not revenue

`revenue_max` is an unbounded integer knapsack over `(duration, price)` and is
kept strictly separate from feasibility, because the mix that fills the most
minutes is not always the mix that earns the most:

| scenario (370 minutes) | best revenue | mix |
|---|---|---|
| flat rate 10/min, with a 15-minute service at 10/min | 3600 | 24 × 15 |
| same, but the 15-minute service priced at 8/min | **3600** | 6 × 60 (the 15 is refused) |
| same, but the 15-minute service priced at 16.7/min | 6000 | 24 × 15 |

The collapse theorem buys minutes. Whether those minutes are worth money is a
pricing question the knapsack answers only when the price is supplied.

## 4. Accounting layers, never summed

```
actual_residue    = sum of per-gap residues                    (nobody moves the agenda)
structural_floor  = sum over days of residue(that day's total)  (each day made contiguous)
recoverable       = actual_residue - structural_floor
```

`recoverable` is what pure compaction returns without selling a single extra
appointment. `residue` is subadditive, so it is never negative — a negative value
would be an instrument defect, not a property of the day.

### Compaction is bounded inside a day

Free minutes are grouped by the day they occur on, and the bound is computed
**per day and then summed** (`compact_minutes`). It is never computed over the
merged pool: a free gap on Monday cannot absorb a free gap on Tuesday, so a bound
that merges them describes a business that does not exist. The difference is not
cosmetic:

| agenda, `C = {60, 75, 120}` | per day | merged |
|---|---|---|
| `((50,), (110,))` | **0** min | 75 min |

Nothing can be compacted inside a 50-minute day or a 110-minute day, while the
merged 160 minutes look almost whole. One undivided list of gaps is one day, so
the old single-day bound is the `n = 1` case of the same function.

The same split holds for money (`compact_revenue`): `V(sum of a day)` versus
`sum of V(gap)`, both exact integer knapsacks of §3. The gap between them is what
resequencing already-booked appointments returns **without touching a single
rate** — the palanca an owner can pull this week, as opposed to adding a service
to the menu. It is published as a bound, never as a promise: it assumes every
booked appointment can in fact be moved.

Note the direction of the last column above: improving the catalog *reduces*
`recoverable` (225 → 30) while *increasing* usable time (135 → 330). The two
numbers answer different questions and must not be added.

## 5. Delay absorption: a rate, not an average

Averages of slack hide the days that collapse. For a set of appointments per
resource, with an optional declared preparation time per resource:

```
slack(i -> j)     = start_j - end_j_prev - lag[resource]
zero-wait slack   = min over transitions
absorption A(eps) = #{ transitions with slack >= eps } / #{ transitions }
```

`A(eps)` is published as the integer pair `(absorbing, total)` and, through
`absorption_fraction`, as an exact `Fraction` — never as a decimal. Fewer than two
appointments on a resource produces `None`, never `0`: an empty denominator is a
state of the computation, not a measured collapse. Slacks are published per
resource; crossing several resources with preparation times is job-shop
scheduling and is reported as **not measured** rather than estimated.

## 6. CLI

```
discrete-capacity-auditor shape   --catalog 60,75,120
discrete-capacity-auditor residue --catalog 30,45 --gaps 50,20
discrete-capacity-auditor day     --catalog 60,75,120 --gaps 50,35,20,110,25,45,70,15
discrete-capacity-auditor revenue --services 60:600,75:750,120:1200 --capacity 370
discrete-capacity-auditor design  --catalog 60,75,120 --gaps 50,35,20,110,25,45,70,15 --candidates 15,20,30,45
discrete-capacity-auditor absorb  --appointments day.json --epsilon 10 --close 600
discrete-capacity-auditor report  --catalog 60,75,120 --gaps 50,35,20,110,25,45,70,15 \
                                  --services 60:600,75:750,120:1200,15:250 \
                                  --candidates 15,20,30,45,90 --out audit.html
discrete-capacity-auditor report  --menu menu.csv --agenda agenda.csv \
                                  --open 09:00 --close 20:00 --out audit.html
discrete-capacity-auditor --self-test
```

### Sheets: the two files a studio already exports

`--menu` and `--agenda` read `.csv` or `.json` with the standard library only, and
accept the same values as the manual flags. Nothing is required to change for
existing callers: `--catalog`, `--gaps` and `--services` keep working, and a
flat list of gaps is one declared day.

| file | required columns | optional |
|---|---|---|
| menu | `duracion_min`, `precio` | `servicio` |
| agenda, free spans | `gap_min` | `fecha` |
| agenda, appointments | `inicio`, `fin` | `fecha`, `apertura`, `cierre`, `estado` |

Semantics that are decisions, not conveniences:

* **A blank price is `NO_COTIZADO`.** The duration stays in the catalog because
  it is bookable; it carries no rate, so the revenue layer never learns a number
  the sheet did not quote. A zero, an average or a neighbour's rate would all be
  invented money. The report names every sold duration that has no rate, so a
  revenue figure never silently omits a service the studio offers.
* **`FUERA DEL MENÚ` is a different fact.** A candidate duration is by
  construction one the menu does not sell, so it is never `NO_COTIZADO`: nothing
  is missing from the sheet, the service simply does not exist yet.
* **`--services` merges over the sheet one rate at a time** (the flag wins for the
  duration it names) and may quote a duration the menu does not sell. That is how
  a candidate gets a hypothetical price without being added to the catalog: its
  rate prices the candidate's own gain and never today's revenue. A rate never
  adds a duration — the catalog comes from the sheet or from `--catalog`.
* **A fractional price is rejected, not rounded.** `600.00` is accepted; `600.50`
  raises `InvalidInput`. Rounding a rate is the owner's decision at the source.
* **One duration, two rates** is rejected: two rates for one duration is not a
  sheet.
* **Appointments need an opening window** (`--open`/`--close`, or `apertura`/
  `cierre` per row, which wins because it is more specific). Overlaps, windows
  that differ inside one day, and appointments outside the declared day are all
  rejected rather than silently repaired.
* A day with no free minute is reported as `(0,)`: a full day is a fact, and the
  residue of nothing is zero.

### Real exports, not the export you wish you had

An owner does not hand over a clean sheet. They hand over what Excel, AgendaPro,
Fresha, Booksy or Google Calendar produced, and every one of those writes a
slightly different file. The reader normalises deterministically, with the
standard library only, and refuses what it cannot read rather than guessing:

* **Encoding and delimiter.** Files are read as `utf-8-sig`, so the BOM Excel
  writes never lands in the first header. The delimiter is sniffed between `,`
  and `;` **on the header line only**, so a rate written `$1,200.00` in a data row
  can never be mistaken for a separator.
* **Header aliases**, case-insensitive and accent-insensitive (`Duración Mín.`,
  `duracion`, `duration`, `minutos` all name the same column): menu
  `servicio|service|nombre|name`, `duracion_min|duracion|duration|minutos|min`,
  `precio|tarifa|price|costo|importe|rate`; agenda
  `fecha|date|dia`, `inicio|hora_inicio|start|start_time`,
  `fin|hora_fin|end|end_time`, `estado|status`.
* **Rates as people write them.** `$1,200.00 MXN`, `600 MXN`, `1 200.00` and
  `1200` are the same integer. `N/A`, `-`, `—` and an empty cell stay
  `NO_COTIZADO`; nothing is imputed. A negative rate is rejected.
* **Clocks as people write them.** `8:00`, `08:00:00`, `8:00 a.m.` and `02:30 PM`
  all normalise to minutes after midnight; `12:00 AM` is 0 and `12:30 PM` is 750.
  An inverted interval or an unreadable cell rejects the **file**, naming the
  line (`row 4: ...`), instead of silently shrinking the day.
* **`Cancelada` is a fact, not a booking.** A row whose `estado` is
  `cancelada|cancelled|no_show|no-show` still has to be a valid interval, but it
  **frees** its span: a cancelled appointment is not occupied time. Dropping the
  row would hide the same minutes; keeping it as busy would hide real capacity.
  It is counted apart, so nothing is lost in either direction.

### The receipt: conservation of rows

Every sheet read publishes a receipt, on the page and in `--json`:

```
Recibo de ingesta · menu.csv: 3 filas leídas = 3 activas + 0 canceladas
                  · agenda.csv: 12 filas leídas = 10 activas + 2 canceladas
```

The identity `filas_leídas == filas_activas + filas_canceladas` is enforced in
the `Receipt` itself, not in the report: a row that vanishes — swallowed by a
dialect, skipped by a blank line handler, lost by a status branch — breaks the
identity and raises `InvalidInput`. Blank lines are not counted because they are
not rows. This is what makes the reader auditable: the numbers on the page can be
traced back to the file the owner sent.

A malformed sheet is a rejected *input* (RC 1). RC 2 stays reserved for the
instrument contradicting itself.

Three worked examples with sheets, agendas and the audit they produce live in
[`ejemplos/`](ejemplos/README.md); `tests/test_ejemplos.py` fails if any of them
stops matching the shipped code.

### Running without PyPI

```
uvx --from git+https://github.com/alexisromtz-lab/discrete-capacity-auditor discrete-capacity --self-test
```

Both `discrete-capacity-auditor` and `discrete-capacity` are declared in
`[project.scripts]`, so the audit runs from a clean machine without a registry
round trip.

All commands emit JSON except `report`, which writes one HTML document — to
stdout, or to `--out`. Exit codes: `0` measurement produced, `1` input rejected
(bad catalog, gap, service or percentile), `2` the self-test failed — that is, the
instrument is wrong, not the input.

### The report is a document, not a second engine

`report` renders the measurement as a single inert HTML page: no script, no
network, no clock. It is a pure function of its arguments, so the same inputs
produce the same bytes and a delivered audit can be filed by its blob. Every
figure on the page comes from the modules above; nothing is re-derived.

One rule of the page is worth naming, because it is the difference between an
audit and a pitch: a tariff sheet may quote durations the menu does not sell yet,
and those are *candidates*. Today's revenue counts only the durations actually
offered, and a candidate without a price is printed as **`NO_COTIZADO`** rather
than estimated.

## 7. Verification

```
python -m discrete_capacity --self-test      # 5610 checks, RC 0
python -m unittest discover -s tests -t .    # 125 tests
```

The self-test compares the Apery machinery against an **independent brute force**
(coin reachability plus a running maximum) over 20 random catalogs, verifies the
collapse theorem over `0..1440`, and pins the falsifiers named above:
`r(50, {30,45}) == 5`, `r(g) == g` for `g in [15,29]`, `r(g) == g mod 15` for
`g >= 30`, `dead_span` against enumeration on four windows, feasibility `!=`
revenue under a promotion, and `None` (not `0`) for an empty transition
denominator. It also pins the sheet readers (a blank rate stays unpriced, a
fractional rate is refused, an `es-MX` sheet with a BOM and `;` reads the same
menu, a cancelled row releases its span and balances the receipt, an inverted
interval is rejected by line) and the compaction bound (`>= 0` for minutes and for
money over 200 random agendas, and days never merged).

The report has its own file because it makes a promise the engine does not: same
inputs, same bytes, no script in the output, and today's revenue computed only
from durations the menu actually sells.

## 8. Boundaries

* Absorption across resources with preparation times: **not measured** (job-shop).
* The 370-minute day in §3 is a declared fixture, not an agenda from any client.
* The catalog in §2 comes from a product seed fixture; production catalogs and
  the demand that never became an appointment are separate measurements, and
  neither is included here.
* The compaction bound assumes booked appointments can be resequenced. It is a
  ceiling, not a plan: the friction of moving a sold appointment is not measured
  here.
* Demand is never estimated. A converted appointment and a lost customer are
  different measurements, and only the first one is in the sheets.

## License

MIT. See `LICENSE`.
