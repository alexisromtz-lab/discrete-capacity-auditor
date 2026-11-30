"""One-page HTML audit: the measurement as a document a menu owner can act on.

The engine is the only source of truth. The report is a pure function of
``(catalog, gaps, services, candidates)`` — no clock, no randomness, no network —
so the same inputs produce the same bytes and a delivered report can be filed by
its blob.

Nothing here re-derives a number the package already computes: residues, the
day accounting, the candidate sweep and the revenue knapsack all arrive from
their own modules, and a disagreement shows up as a test failure rather than as a
second opinion.
"""

from __future__ import annotations

import html
from typing import Iterable, Sequence

from .day import _gaps as validated_gaps
from .day import actual_residue, compact_minutes, compact_revenue, structural_floor
from .design import measure, rank
from .ingest import Receipt
from .revenue import revenue_max
from .semigroup import (
    DAY_MINUTES,
    InvalidInput,
    catalog_key,
    dead_span,
    phantom_mass,
    residue_ceiling,
    shape,
)

_CSS = """
:root{--ink:#fafafa;--dim:#a1a1aa;--bg:#18181b;--card:#27272a;--line:#3f3f46;
      --amber:#fbbf24;--cyan:#22d3ee;--dead:#52525b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
     font:16px/1.5 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;
     -webkit-font-smoothing:antialiased}
main{max-width:60rem;margin:0 auto;padding:3rem 1.5rem 4rem}
.eyebrow{color:var(--cyan);font-size:.75rem;letter-spacing:.18em;text-transform:uppercase;margin:0 0 .75rem}
h1{font-size:2rem;line-height:1.15;margin:0 0 .5rem;letter-spacing:-.02em}
.sub{color:var(--dim);margin:0 0 2.5rem}
.sub b{color:var(--ink);font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(12rem,1fr));gap:1px;
      background:var(--line);border:1px solid var(--line);margin:0 0 2rem}
.card{background:var(--card);padding:1.25rem}
.card .k{color:var(--dim);font-size:.75rem;letter-spacing:.1em;text-transform:uppercase;margin:0 0 .5rem}
.card .v{font-size:2.25rem;font-weight:700;letter-spacing:-.03em;margin:0}
.card .v small{font-size:.875rem;font-weight:500;color:var(--dim);letter-spacing:0}
.card .n{color:var(--dim);font-size:.8125rem;margin:.5rem 0 0}
.amber .v{color:var(--amber)}.cyan .v{color:var(--cyan)}
.bar{display:flex;height:12px;border:1px solid var(--line);margin:0 0 .5rem}
.bar i{display:block;height:100%}
.bar .live{background:var(--amber)}.bar .dead{background:var(--dead)}
.legend{color:var(--dim);font-size:.8125rem;margin:0 0 2.5rem}
h2{font-size:1.125rem;margin:2.5rem 0 1rem;letter-spacing:-.01em}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}
th{text-align:right;font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;
   color:var(--dim);font-weight:600;padding:.5rem .75rem;border-bottom:1px solid var(--line)}
th:first-child,td:first-child{text-align:left}
td{text-align:right;padding:.65rem .75rem;border-bottom:1px solid var(--line);font-size:.9375rem}
tr.win td{color:var(--amber);font-weight:600}
td.none{color:var(--dim);font-style:italic}
ul{color:var(--dim);font-size:.875rem;margin:0;padding-left:1.25rem}
li{margin:.35rem 0}
li b{color:var(--ink);font-weight:600}
footer{margin-top:3rem;padding-top:1.25rem;border-top:1px solid var(--line);
       color:var(--dim);font-size:.75rem}
"""


def _tenths(part: int, whole: int) -> int:
    """``part/whole`` in tenths of a percent, rounded half up, without a float."""
    if whole <= 0:
        raise InvalidInput("cannot express a fraction of an empty total")
    return (2000 * part + whole) // (2 * whole)


def _pct(part: int, whole: int) -> str:
    tenths = _tenths(part, whole)
    return f"{tenths // 10}.{tenths % 10}%"


def _money(amount: int, currency: str) -> str:
    return f"{amount:,} {currency}".replace(",", " ")



def _receipt_note(ingest: Sequence[Receipt]) -> str:
    """One line per sheet: rows read = active + cancelled, and what stayed unpriced.

    The identity is printed even when the third term is zero: a printed zero is the
    evidence that cancellations were looked for, not that the column was ignored.
    """
    if not ingest:
        return ""
    def counted(count: int, singular: str, plural: str) -> str:
        return f"{count} {singular if count == 1 else plural}"

    parts = []
    for receipt in ingest:
        text = (
            f"<b>{html.escape(receipt.source)}</b>: "
            f"{counted(receipt.rows_read, 'fila leída', 'filas leídas')} = "
            f"{counted(receipt.rows_active, 'activa', 'activas')} + "
            f"{counted(receipt.rows_cancelled, 'cancelada', 'canceladas')}"
        )
        if receipt.rows_cancelled:
            text += " (liberadas)"
        if receipt.rows_unpriced:
            text += f" · {receipt.rows_unpriced} sin tarifa, quedan NO_COTIZADO"
        parts.append(text)
    return '<p class="legend">Recibo de ingesta · ' + " · ".join(parts) + "</p>"


def _day_revenue(services: Iterable[tuple[int, int]], gaps: Sequence[int]) -> int:
    """Exact per-gap integer knapsack: every gap sells whatever fits inside it."""
    return sum(revenue_max(services, g)[0] for g in gaps)


def render_html(
    catalog: Iterable[int],
    gaps: Iterable[int],
    services: Iterable[tuple[int, int]] | None = None,
    candidates: Sequence[int] = (),
    currency: str = "MXN",
    title: str = "Auditoría de capacidad",
    days: Sequence[Sequence[int]] | None = None,
    ingest: Sequence[Receipt] = (),
) -> str:
    """Render the whole audit as one inert HTML document (no script, no network).

    ``days`` groups the gaps by the day they belong to. Compaction is bounded
    inside a day, so the day grouping is part of the measurement, not a display
    detail: merging Monday and Tuesday into one contiguous pool would publish a
    bound for a business that cannot exist. One undivided list is one day.

    ``ingest`` is the receipt of the sheets the numbers came from: how many rows
    were read, how many blocked a minute, how many were released as cancelled.
    A report that hides which rows it ignored cannot be checked against the export
    the owner sent.
    """
    key = catalog_key(catalog)
    values = validated_gaps(gaps)
    currency = html.escape(currency, quote=False)
    total = sum(values)
    info = shape(key)
    lost = actual_residue(key, values)
    sellable = total - lost
    declared = tuple(validated_gaps(day) for day in days) if days is not None else (values,)
    if not declared:
        raise InvalidInput("empty agenda: no day to account for")
    floor = sum(structural_floor(key, day) for day in declared)
    compact = compact_minutes(key, declared)
    services = tuple(services) if services else None
    price_of = dict(services) if services else {}
    # Today's revenue uses the prices of the durations actually offered; a tariff
    # sheet may quote durations the menu does not sell yet, and those are candidates.
    priced_now = tuple((d, p) for d, p in (services or ()) if d in key)
    today = _day_revenue(priced_now, values) if priced_now else None

    # A candidate is by construction a duration the menu does not sell, so an
    # unquoted one is outside the menu, not a quoted service missing its rate.
    outside = "FUERA DEL MENÚ"
    ordered = rank(measure(key, values, c) for c in candidates if c not in key)
    rows = []
    for index, cand in enumerate(ordered):
        priced = cand.duration in price_of
        if priced and today is not None:
            after = _day_revenue(priced_now + ((cand.duration, price_of[cand.duration]),), values)
            money = _money(after, currency)
            gain = f"{after - today:+,}".replace(",", " ") + f" {currency}"
        else:
            money = gain = outside
        delta_minutes = cand.usable_minutes - sellable
        cells = [
            f"{cand.duration} min",
            str(cand.gcd_after),
            f"{cand.usable_minutes}",
            f"{delta_minutes:+d}",
            f"{cand.residue_ceiling}",
            money,
            gain,
        ]
        klass = ' class="win"' if index == 0 else ""
        none = "" if (priced and today is not None) else ' class="none"'
        body = "".join(
            f"<td{none}>{cell}</td>" if i >= 5 else f"<td>{cell}</td>"
            for i, cell in enumerate(cells)
        )
        rows.append(f"<tr{klass}>{body}</tr>")

    table = (
        "<table><thead><tr>"
        "<th>Duración añadida</th><th>mcd</th><th>Minutos vendibles</th>"
        "<th>Δ minutos</th><th>Residuo máximo</th><th>Ingreso/agenda</th><th>Δ ingreso</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
        if rows
        else '<p class="legend">Sin duraciones candidatas declaradas.</p>'
    )

    ingest_note = _receipt_note(ingest)
    live_tenths = _tenths(sellable, total)
    dead_tenths = 1000 - live_tenths
    scope = (
        "por jornada declarada"
        if len(declared) == 1
        else f"por las {len(declared)} jornadas declaradas"
    )
    if today is not None:
        money_note = (
            '<p class="legend">Ingreso de hoy, con las tarifas del catálogo actual: '
            f"<b>{_money(today, currency)}</b> {scope}.</p>"
        )
    elif price_of:
        money_note = (
            '<p class="legend">Ninguna duración del catálogo actual tiene tarifa en la '
            "hoja de precios: el ingreso de hoy queda NO_COTIZADO.</p>"
        )
    else:
        money_note = ""
    unpriced = tuple(d for d in key if d not in price_of)
    if today is not None and unpriced:
        missing = ", ".join(f"{d} min" for d in unpriced)
        money_note += (
            '<p class="legend">Sin tarifa en la hoja: <b>'
            f"{missing}</b>. Queda fuera del ingreso de hoy y del dinero de compactar: "
            "no se estima.</p>"
        )
    if today is not None:
        money_note += (
            '<p class="legend">Ingreso/agenda es un <b>techo</b>: supone que todo minuto '
            "libre se vende al mejor mix del catálogo. No es la caja de hoy.</p>"
        )
        as_it_stands, compacted = compact_revenue(priced_now, declared)
        lever_money = _money(compacted - as_it_stands, currency)
        today_note = (
            f"Hoy, con cada hueco llenado por separado ({scope}): "
            f"<b>{_money(as_it_stands, currency)}</b>; con la masa libre contigua: "
            f"<b>{_money(compacted, currency)}</b>."
        )
    else:
        lever_money = "NO_COTIZADO"
        today_note = (
            "Sin tarifa cotizada para las duraciones del catálogo, el dinero de la "
            "palanca de compactación queda <b>NO_COTIZADO</b>."
        )
    winner = ordered[0] if ordered else None
    fill_minutes = f"{winner.usable_minutes - sellable} min" if winner else "—"
    fill_money = (
        _money(
            _day_revenue(priced_now + ((winner.duration, price_of[winner.duration]),), values)
            - today,
            currency,
        )
        if winner and today is not None and winner.duration in price_of
        else "FUERA DEL MENÚ"
    )
    levers = (
        "<table><thead><tr><th>Palanca</th><th>Minutos</th>"
        "<th>Techo de ingreso por jornada</th></tr></thead><tbody>"
        "<tr class=\"win\"><td>Compactar la agenda: resecuenciar citas ya vendidas</td>"
        f"<td>{compact} min</td><td>{lever_money}</td></tr>"
        "<tr><td>Rellenar: añadir una duración al menú</td>"
        f"<td>{fill_minutes}</td><td>{fill_money}</td></tr>"
        "</tbody></table>"
    )
    verdict = (
        f"La primera fila es la que más minutos vendibles recupera: "
        f"añadir <b>{winner.duration} min</b> sube el aprovechamiento de "
        f"{_pct(sellable, total)} a {_pct(winner.usable_minutes, total)}. "
        "<b>mcd</b> es el máximo común divisor del catálogo con esa duración "
        "añadida: la rejilla más fina que el menú puede llenar."
        if winner
        else "Declara duraciones candidatas para ver qué añadir al catálogo."
    )

    return f"""<!doctype html>
<html lang="es">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>{_CSS}</style>
<main>
<header>
<p class="eyebrow">Aritmética entera exacta · sin estimaciones</p>
<h1>{html.escape(title)}</h1>
<p class="sub">Catálogo <b>{', '.join(str(c) for c in key)} min</b> · mínimo del catálogo
<b>{info.minimum_block} min</b> · <b>{total} min</b> libres en <b>{len(values)}</b> huecos
· <b>{len(declared)}</b> jornada{'s' if len(declared) != 1 else ''}</p>
{ingest_note}</header>

<section class="grid">
<div class="card cyan"><p class="k">Vendible hoy</p>
<p class="v">{sellable}<small> min</small></p>
<p class="n">{_pct(sellable, total)} del tiempo libre</p></div>
<div class="card"><p class="k">Muerto hoy</p>
<p class="v">{lost}<small> min</small></p>
<p class="n">{_pct(lost, total)} que ningún servicio llena</p></div>
<div class="card amber"><p class="k">Recuperable compactando</p>
<p class="v">{compact}<small> min</small></p>
<p class="n">sin vender una sola cita más · cota</p></div>
<div class="card"><p class="k">Techo estructural</p>
<p class="v">{floor}<small> min</small></p>
<p class="n">residuo si la jornada fuera contigua</p></div>
</section>

<div class="bar"><i class="live" style="width:{live_tenths // 10}.{live_tenths % 10}%"></i
><i class="dead" style="width:{dead_tenths // 10}.{dead_tenths % 10}%"></i></div>
<p class="legend">{sellable} min vendibles · {lost} min muertos · sobre {total} min libres</p>

<h2>Dos palancas, medidas por separado</h2>
{levers}
<p class="legend">{today_note} Compactar es una <b>cota</b>: supone que toda la masa
libre de cada jornada puede hacerse contigua resecuenciando citas que ya están vendidas,
sin subir una sola tarifa. Los pesos de esa fila son el valor de los minutos que hoy no
caben en ningún servicio, no caja: para cobrarlos hace falta que llegue la demanda.
Rellenar exige una decisión de menú y una duración nueva.</p>

<h2>Qué cambiaría cada duración añadida</h2>
{table}
{money_note}
<p class="legend">{verdict}</p>

<h2>Qué no mide este informe</h2>
<ul>
<li><b>Demanda.</b> Cuánto se vende no se estima aquí: se mide aparte o no se mide.</li>
<li><b>Precio sin cotizar.</b> Una duración que la hoja lista sin precio aparece como
<b>NO_COTIZADO</b> y una que el menú no vende como <b>FUERA DEL MENÚ</b>: en ningún caso
se rellena el hueco con un número.</li>
<li><b>Demanda que no llegó a ser cita.</b> La agenda declarada mide lo que está
vendido y lo que quedó libre; el cliente que nunca reservó no aparece aquí y no se estima.</li>
<li><b>Ingreso.</b> Es un knapsack entero por hueco con las tarifas dadas; no incluye
ausencias, overbooking ni tarifa dinámica. Capacidad y dinero son capas distintas y
no se suman.</li>
<li><b>Compactación entre días.</b> La cota se mide dentro de cada jornada declarada
y se suma: un hueco del lunes no absorbe un hueco del martes.</li>
<li><b>Residuo <i>vs.</i> conteo.</b> Los {dead_span(key, min(values), max(values))} largos
100 % muertos del rango medido son una función de {info.minimum_block} min, no del
resto del catálogo; el número sensible al menú es la masa de residuo,
{phantom_mass(key, min(values), max(values))} min sobre ese rango, con un máximo de
{residue_ceiling(key, min(values), max(values))} min en un solo hueco.</li>
</ul>

<footer>discrete-capacity-auditor · MIT · mismo insumo, mismo archivo: sin reloj,
sin red, sin estado. Rango de residuo medido: [0, {DAY_MINUTES}] min.</footer>
</main>
</html>
"""
