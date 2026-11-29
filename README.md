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
actual_residue    = sum of per-gap residues      (minutes lost if nobody moves the agenda)
structural_floor  = residue of the total free time (optimistic: all gaps made contiguous)
recoverable       = actual_residue - structural_floor
```

`recoverable` is what pure compaction returns without selling a single extra
appointment. `residue` is subadditive, so it is never negative — a negative value
would be an instrument defect, not a property of the day.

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
discrete-capacity-auditor --self-test
```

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
python -m discrete_capacity --self-test      # 5189 checks, RC 0
python -m unittest discover -s tests -t .    # 70 tests
```

The self-test compares the Apery machinery against an **independent brute force**
(coin reachability plus a running maximum) over 20 random catalogs, verifies the
collapse theorem over `0..1440`, and pins the falsifiers named above:
`r(50, {30,45}) == 5`, `r(g) == g` for `g in [15,29]`, `r(g) == g mod 15` for
`g >= 30`, `dead_span` against enumeration on four windows, feasibility `!=`
revenue under a promotion, and `None` (not `0`) for an empty transition
denominator.

The report has its own file because it makes a promise the engine does not: same
inputs, same bytes, no script in the output, and today's revenue computed only
from durations the menu actually sells.

## 8. Boundaries

* Absorption across resources with preparation times: **not measured** (job-shop).
* The 370-minute day in §3 is a declared fixture, not an agenda from any client.
* The catalog in §2 comes from a product seed fixture; production catalogs and
  the demand that never became an appointment are separate measurements, and
  neither is included here.

## License

MIT. See `LICENSE`.
