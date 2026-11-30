"""Deterministic ingestion of the two sheets a studio already exports.

* a **menu** -- durations and rates. An empty price means the duration exists and
  its rate does not: ``None``, never ``0``, never an average, never an estimate.
  That distinction is the whole point of the file: a report that fills a blank
  price with the mean of its neighbours has invented a number no owner can bill.
* an **agenda** -- either free spans in minutes (``gap_min``) or booked
  appointments (``inicio``/``fin``) plus the opening window, which is what turns
  appointments into free spans.

Nothing here measures. It validates text into exact integers and hands them to
the rest of the package, so a malformed sheet is a rejected input rather than a
half-valid audit. Floats are rejected on purpose: this instrument is integer
exact, and rounding a rate is the owner's decision at the source, not ours.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from .revenue import clean_services
from .semigroup import InvalidInput, catalog_key

_MISSING = object()

_DURATION_KEYS = ("duracion_min", "duracion", "duration_min", "duration", "minutos")
_PRICE_KEYS = ("precio", "price", "tarifa")
_GAP_KEYS = ("gap_min", "hueco_min", "hueco", "gap", "minutos_libres")
_DATE_KEYS = ("fecha", "date", "dia")
_START_KEYS = ("inicio", "start", "entrada")
_END_KEYS = ("fin", "end", "salida")
_OPEN_KEYS = ("apertura", "open", "abre")
_CLOSE_KEYS = ("cierre", "close", "cierra")


def _norm(row: dict) -> dict[str, object]:
    """Lower-case the headers and drop empty cells, so ``""`` and absence agree."""
    out: dict[str, object] = {}
    for key, value in row.items():
        if key is None:
            continue
        name = str(key).strip().lower()
        if isinstance(value, str):
            text = value.strip()
            if text:
                out[name] = text
        elif value is not None:
            out[name] = value
    return out


def _field(row: dict[str, object], names: tuple[str, ...], label: str, required: bool = True):
    for name in names:
        if name in row:
            return row[name]
    if required:
        raise InvalidInput(f"{label}: missing column, expected one of {', '.join(names)}")
    return _MISSING


def _int(value: object, label: str) -> int:
    """Exact integer from a cell. A zero fraction (``600.00``) is accepted; rounding is not."""
    if isinstance(value, bool):
        raise InvalidInput(f"{label} must be an integer, got a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value != int(value):
            raise InvalidInput(
                f"{label} is fractional ({value!r}): the instrument is integer-exact, "
                "round the sheet at its source, not here"
            )
        return int(value)
    if not isinstance(value, str):
        raise InvalidInput(f"{label} must be text or an integer, got {type(value).__name__}")
    text = value.strip()
    if not text:
        raise InvalidInput(f"{label} is empty")
    if "." in text:
        whole, _, fraction = text.partition(".")
        if fraction.strip("0"):
            raise InvalidInput(
                f"{label} is fractional ({value!r}): the instrument is integer-exact, "
                "round the sheet at its source, not here"
            )
        text = whole
    try:
        return int(text)
    except ValueError:
        raise InvalidInput(f"{label} is not an integer: {value!r}") from None


def clock(value: object, label: str) -> int:
    """Minutes from midnight: ``"09:30"`` -> 570, ``570`` -> 570. No timezone, no clock."""
    if isinstance(value, int) and not isinstance(value, bool):
        if value < 0:
            raise InvalidInput(f"{label} must not be negative: {value}")
        return value
    if not isinstance(value, str):
        raise InvalidInput(f"{label} must be HH:MM or minutes from midnight, got {value!r}")
    text = value.strip()
    if ":" not in text:
        return _int(text, label)
    hours, _, minutes = text.partition(":")
    h = _int(hours, f"{label} hours")
    m = _int(minutes, f"{label} minutes")
    if h < 0 or not 0 <= m < 60:
        raise InvalidInput(f"{label} is not a valid HH:MM time: {value!r}")
    return h * 60 + m


def _records(path: Path) -> list[dict[str, object]]:
    """Rows of one CSV or JSON file, headers normalised. The only file reader here."""
    if not path.is_file():
        raise InvalidInput(f"{path}: no such file")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                raise InvalidInput(f"{path}: the sheet has no header row")
            return [_norm(row) for row in reader]
    if suffix == ".json":
        with path.open(encoding="utf-8") as handle:
            try:
                payload = json.load(handle)
            except json.JSONDecodeError as error:
                raise InvalidInput(f"{path}: invalid JSON ({error.msg} at line {error.lineno})") from None
        if isinstance(payload, dict):
            for key in ("menu", "agenda", "citas", "appointments", "rows", "servicios", "huecos"):
                if key in payload:
                    payload = payload[key]
                    break
            else:
                raise InvalidInput(
                    f"{path}: JSON object needs one of menu, agenda, citas, appointments, rows"
                )
        if not isinstance(payload, list):
            raise InvalidInput(f"{path}: expected a list of records, got {type(payload).__name__}")
        rows = []
        for item in payload:
            if not isinstance(item, dict):
                raise InvalidInput(f"{path}: every record must be an object, got {item!r}")
            rows.append(_norm(item))
        return rows
    raise InvalidInput(f"{path}: expected a .csv or .json sheet, got {suffix or 'no extension'}")


@dataclass(frozen=True)
class Menu:
    """A tariff sheet: every listed duration, plus the subset that carries a rate.

    ``catalog`` includes unpriced durations because they are still durations the
    business can book; ``prices`` is only what the sheet actually quotes, so the
    revenue layer never learns a number that is not on the sheet.
    """

    catalog: tuple[int, ...]
    prices: tuple[tuple[int, int], ...]
    unpriced: tuple[int, ...]

    @property
    def price_map(self) -> dict[int, int]:
        return dict(self.prices)


def read_menu(path: str | Path) -> Menu:
    """Read ``duracion_min``/``precio`` rows; a blank price is NO_COTIZADO, not zero."""
    source = Path(path)
    rows = _records(source)
    if not rows:
        raise InvalidInput(f"{source}: empty menu")
    durations: list[int] = []
    quotes: list[tuple[int, int]] = []
    unpriced: list[int] = []
    seen: dict[int, int] = {}
    for index, row in enumerate(rows, start=2):
        where = f"{source}:row {index}"
        duration = _int(_field(row, _DURATION_KEYS, f"{where} duration"), f"{where} duracion_min")
        if duration <= 0:
            raise InvalidInput(f"{where}: non-positive duration {duration}")
        raw_price = _field(row, _PRICE_KEYS, f"{where} price", required=False)
        if raw_price is _MISSING:
            unpriced.append(duration)
        else:
            price = _int(raw_price, f"{where} precio")
            if price < 0:
                raise InvalidInput(f"{where}: negative price {price}")
            if duration in seen and seen[duration] != price:
                raise InvalidInput(
                    f"{where}: duration {duration} is quoted twice "
                    f"({seen[duration]} and {price}); two rates for one duration is not a sheet"
                )
            seen[duration] = price
            quotes.append((duration, price))
        durations.append(duration)
    catalog = catalog_key(durations)
    prices = clean_services(quotes) if quotes else ()
    return Menu(catalog=catalog, prices=prices, unpriced=tuple(sorted(set(unpriced))))


@dataclass(frozen=True)
class Agenda:
    """Free spans, grouped by declared day. Compaction is bounded inside a day, never across."""

    days: tuple[tuple[int, ...], ...]
    kind: str

    @property
    def gaps(self) -> tuple[int, ...]:
        return tuple(g for day in self.days for g in day)

    @property
    def total_minutes(self) -> int:
        return sum(self.gaps)


def read_agenda(
    path: str | Path,
    opening: object = None,
    closing: object = None,
) -> Agenda:
    """Read free spans directly, or appointments plus their opening window.

    ``opening``/``closing`` are HH:MM or minutes; a sheet may also carry
    ``apertura``/``cierre`` per row, which wins over the flags because it is more
    specific. A day left with no free minute is reported as ``(0,)``: a full day
    is a fact, and the residue of nothing is zero.
    """
    source = Path(path)
    rows = _records(source)
    if not rows:
        raise InvalidInput(f"{source}: empty agenda")

    if any(_field(row, _GAP_KEYS, "", required=False) is not _MISSING for row in rows):
        return _agenda_of_gaps(source, rows)
    return _agenda_of_appointments(source, rows, opening, closing)


def _agenda_of_gaps(source: Path, rows: list[dict[str, object]]) -> Agenda:
    per_day: dict[str, list[int]] = {}
    for index, row in enumerate(rows, start=2):
        where = f"{source}:row {index}"
        gap = _int(_field(row, _GAP_KEYS, f"{where} gap"), f"{where} gap_min")
        if gap < 0:
            raise InvalidInput(f"{where}: negative free span {gap}")
        date = _field(row, _DATE_KEYS, f"{where} fecha", required=False)
        per_day.setdefault("" if date is _MISSING else str(date), []).append(gap)
    days = tuple(tuple(per_day[key]) for key in sorted(per_day))
    return Agenda(days=days, kind="gaps")


def _agenda_of_appointments(
    source: Path,
    rows: list[dict[str, object]],
    opening: object,
    closing: object,
) -> Agenda:
    global_open = None if opening is None else clock(opening, "--open")
    global_close = None if closing is None else clock(closing, "--close")
    windows: dict[str, tuple[int, int]] = {}
    spans: dict[str, list[tuple[int, int]]] = {}
    for index, row in enumerate(rows, start=2):
        where = f"{source}:row {index}"
        date = _field(row, _DATE_KEYS, f"{where} fecha", required=False)
        key = "" if date is _MISSING else str(date)
        row_open = _field(row, _OPEN_KEYS, f"{where} apertura", required=False)
        row_close = _field(row, _CLOSE_KEYS, f"{where} cierre", required=False)
        start = clock(_field(row, _START_KEYS, f"{where} inicio"), f"{where} inicio")
        end = clock(_field(row, _END_KEYS, f"{where} fin"), f"{where} fin")
        if end <= start:
            raise InvalidInput(f"{where}: appointment ends at {end} before it starts at {start}")

        day_open = clock(row_open, f"{where} apertura") if row_open is not _MISSING else global_open
        day_close = clock(row_close, f"{where} cierre") if row_close is not _MISSING else global_close
        if day_open is None or day_close is None:
            raise InvalidInput(
                f"{where}: an appointment agenda needs an opening window "
                "(--open/--close or apertura/cierre columns): free time is not derivable without it"
            )
        if day_close <= day_open:
            raise InvalidInput(f"{where}: closing {day_close} is not after opening {day_open}")
        if start < day_open or end > day_close:
            raise InvalidInput(
                f"{where}: appointment [{start}, {end}] falls outside the declared day "
                f"[{day_open}, {day_close}]"
            )
        known = windows.get(key)
        if known is None:
            windows[key] = (day_open, day_close)
        elif known != (day_open, day_close):
            raise InvalidInput(
                f"{where}: day {key or '(single)'} declares two different windows "
                f"{known} and {(day_open, day_close)}"
            )
        spans.setdefault(key, []).append((start, end))

    days: list[tuple[int, ...]] = []
    for key in sorted(spans):
        day_open, day_close = windows[key]
        booked = sorted(spans[key])
        free: list[int] = []
        cursor = day_open
        for start, end in booked:
            if start < cursor:
                raise InvalidInput(
                    f"{source}: overlapping appointments on day {key or '(single)'} at minute {start}"
                )
            free.append(start - cursor)
            cursor = end
        free.append(day_close - cursor)
        days.append(tuple(free) if any(g > 0 for g in free) else (0,))
    return Agenda(days=tuple(days), kind="appointments")
