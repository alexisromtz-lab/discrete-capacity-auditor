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
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from .revenue import clean_services
from .semigroup import InvalidInput, catalog_key

_MISSING = object()

_DURATION_KEYS = (
    "duracion_min",
    "duracion",
    "duration_min",
    "duration",
    "minutos",
    "minutos_duracion",
)
_PRICE_KEYS = ("precio", "price", "tarifa", "costo", "cost", "importe", "rate")
_GAP_KEYS = ("gap_min", "hueco_min", "hueco", "gap", "minutos_libres", "free_min")
_DATE_KEYS = ("fecha", "date", "dia", "day")
_START_KEYS = ("inicio", "hora_inicio", "start", "start_time", "entrada", "desde")
_END_KEYS = ("fin", "hora_fin", "end", "end_time", "salida", "hasta")
_OPEN_KEYS = ("apertura", "open", "abre", "hora_apertura")
_CLOSE_KEYS = ("cierre", "close", "cierra", "hora_cierre")
_STATUS_KEYS = ("estado", "status", "state", "situacion")
# A cancelled appointment is not a booked minute: it frees the span it would have
# occupied and is counted apart, never dropped in silence.
_CANCELLED = frozenset(
    {
        "cancelada",
        "cancelado",
        "cancelled",
        "canceled",
        "cancel",
        "no_show",
        "no_show_up",
        "noshow",
        "no_asistio",
        "ausente",
    }
)

_SEPARATORS = (",", ";")
_THOUSANDS = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")
_CLOCK = re.compile(r"^\d{1,2}:\d{2}(?::\d{2})?$")
_MERIDIEM = re.compile(r"^(.*?)\s*(a\.?\s*m\.?|p\.?\s*m\.?)$", re.IGNORECASE)


def _fold(text: str) -> str:
    """Header/value key: lower case, no accents, no punctuation, single underscores.

    ``Duración Mín.`` and ``duracion_min`` are the same column; an export that
    writes its headers in Spanish with accents cannot be a different file from the
    one that writes them in English without them.
    """
    plain = "".join(
        char
        for char in unicodedata.normalize("NFD", text)
        if not unicodedata.combining(char)
    )
    return re.sub(r"[^a-z0-9]+", "_", plain.strip().lower()).strip("_")


def _norm(row: dict) -> dict[str, object]:
    """Lower-case the headers and drop empty cells, so ``""`` and absence agree."""
    out: dict[str, object] = {}
    for key, value in row.items():
        if key is None:
            continue
        name = _fold(str(key))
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


_NO_RATE = frozenset(
    {"n_a", "na", "no_cotizado", "sin_tarifa", "sin_precio", "null", "none", "pendiente"}
)


def _money(value: object, label: str) -> int | None:
    """An exact integer amount, or ``None`` when the cell declares no rate at all.

    ``"$1,200.00"`` and ``"600 MXN"`` are the same number; ``"N/A"`` and ``"-"``
    are the same absence. The absence is returned as ``None`` so the caller can
    print NO_COTIZADO: a zero here would be a price the owner never quoted.
    """
    if isinstance(value, str):
        text = value.strip()
        if not text or text in {"-", "\u2013", "\u2014"} or _fold(text) in _NO_RATE:
            return None
        cleaned = re.sub(r"[^0-9.,+\-]", "", text)
        if not cleaned:
            return None
        # es-MX writes thousands with a comma; a decimal comma is refused below
        # rather than guessed, because guessing a price is the one thing this file
        # must never do.
        value = re.sub(r"(?<=\d),(?=\d{3}\b)", "", cleaned)
    return _int(value, label)


def clock(value: object, label: str) -> int:
    """Minutes from midnight: ``"09:30"``, ``"9:30 AM"``, ``"14:30:00"``, ``570``."""
    if isinstance(value, int) and not isinstance(value, bool):
        if value < 0:
            raise InvalidInput(f"{label} must not be negative: {value}")
        return value
    if not isinstance(value, str):
        raise InvalidInput(f"{label} must be HH:MM or minutes from midnight, got {value!r}")
    text = value.strip()
    meridiem = _MERIDIEM.match(text)
    evening = morning = False
    if meridiem:
        text = meridiem.group(1).strip()
        evening = meridiem.group(2).lower().startswith("p")
        morning = not evening
    elif text.upper().endswith(("AM", "PM")):
        evening = text.upper().endswith("PM")
        morning = not evening
        text = text[:-2].strip()
    if ":" not in text:
        if morning or evening:
            raise InvalidInput(f"{label} mixes AM/PM with a bare number: {value!r}")
        return _int(text, label)
    if not _CLOCK.match(text):
        # HH:MM with optional seconds, both zero-padded: "9:5:0" is not a time a
        # calendar writes, and guessing which field was dropped invents an hour.
        raise InvalidInput(f"{label} is not a valid HH:MM time: {value!r}")
    hours, minutes = text.split(":")[:2]
    h = _int(hours, f"{label} hours")
    m = _int(minutes, f"{label} minutes")
    if not 0 <= m < 60:
        raise InvalidInput(f"{label} is not a valid HH:MM time: {value!r}")
    if evening and h < 12:
        h += 12
    elif morning and h == 12:
        h = 0
    if h < 0:
        raise InvalidInput(f"{label} must not be negative: {value!r}")
    return h * 60 + m


def _delimiter(header: str) -> str:
    """The one separator the header declares. Commas in ``$1,200.00`` never reach here.

    Only the header row is sniffed, and only between ``,`` and ``;``: an es-MX
    export that writes ``Servicio;Duraci\u00f3n;Precio`` and an international one that
    writes ``service,duration,price`` are the same sheet in two dialects. A tie
    (a single column) goes to ``,`` so the error names a missing column, not a
    mysterious delimiter.
    """
    counts = {}
    for candidate in _SEPARATORS:
        try:
            counts[candidate] = len(next(csv.reader([header], delimiter=candidate)))
        except csv.Error:  # pragma: no cover - csv only raises on absurd quoting
            counts[candidate] = 0
    return max(_SEPARATORS, key=lambda candidate: (counts[candidate], candidate == ","))


def _records(path: Path) -> list[tuple[int, dict[str, object]]]:
    """``(line, row)`` of one CSV or JSON file, headers normalised. The only file reader here.

    The line number is the file's own (``csv`` counts the physical line, so a value
    wrapped in quotes still reports where it starts), which is what makes RC 1
    actionable on a 300-row export.
    """
    if not path.is_file():
        raise InvalidInput(f"{path}: no such file")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            header = handle.readline()
            if not header.strip():
                raise InvalidInput(f"{path}: the sheet has no header row")
            handle.seek(0)
            reader = csv.DictReader(handle, delimiter=_delimiter(header))
            if not reader.fieldnames:
                raise InvalidInput(f"{path}: the sheet has no header row")
            rows: list[tuple[int, dict[str, object]]] = []
            for row in reader:
                extra = row.pop(None, None)  # type: ignore[arg-type]
                if extra and any(str(cell).strip() for cell in extra):
                    raise InvalidInput(
                        f"{path}:row {reader.line_num}: more cells than the header declares "
                        f"({len(reader.fieldnames)}); the delimiter may be wrong or an amount "
                        "may need quoting"
                    )
                normalised = _norm(row)
                if normalised:
                    rows.append((reader.line_num, normalised))
            return rows
    if suffix == ".json":
        with path.open(encoding="utf-8-sig") as handle:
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
        for index, item in enumerate(payload, start=1):
            if not isinstance(item, dict):
                raise InvalidInput(f"{path}:row {index}: every record must be an object, got {item!r}")
            normalised = _norm(item)
            if normalised:
                rows.append((index, normalised))
        return rows
    raise InvalidInput(f"{path}: expected a .csv or .json sheet, got {suffix or 'no extension'}")


@dataclass(frozen=True)
class Receipt:
    """What the sheet claimed, and what the reader did with each row.

    The identity ``rows_read == rows_active + rows_cancelled`` is the whole point:
    a row that is neither used nor declared cancelled has vanished, and a reader
    that loses rows in silence shrinks the free time it publishes.
    """

    source: str
    kind: str
    rows_read: int
    rows_active: int
    rows_cancelled: int = 0
    rows_unpriced: int = 0

    def __post_init__(self) -> None:
        if self.rows_read != self.rows_active + self.rows_cancelled:
            raise InvalidInput(
                f"{self.source}: the ingest receipt does not balance - {self.rows_read} rows "
                f"read, {self.rows_active} active, {self.rows_cancelled} cancelled: "
                "a row was neither used nor declared"
            )

    def as_dict(self) -> dict[str, object]:
        return {
            "source": self.source,
            "kind": self.kind,
            "rows_read": self.rows_read,
            "rows_active": self.rows_active,
            "rows_cancelled_released": self.rows_cancelled,
            "rows_unpriced": self.rows_unpriced,
        }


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
    # The receipt describes the file, not the measurement: two exports of the same
    # menu are the same menu.
    receipt: Receipt | None = field(default=None, compare=False)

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
    for line, row in rows:
        where = f"{source}:row {line}"
        duration = _int(_field(row, _DURATION_KEYS, f"{where} duration"), f"{where} duracion_min")
        if duration <= 0:
            raise InvalidInput(f"{where}: non-positive duration {duration}")
        raw_price = _field(row, _PRICE_KEYS, f"{where} price", required=False)
        price = None if raw_price is _MISSING else _money(raw_price, f"{where} precio")
        if price is None:
            unpriced.append(duration)
        else:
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
    receipt = Receipt(
        source=source.name,
        kind="menu",
        rows_read=len(rows),
        rows_active=len(rows),
        rows_unpriced=len(unpriced),
    )
    return Menu(
        catalog=catalog,
        prices=prices,
        unpriced=tuple(sorted(set(unpriced))),
        receipt=receipt,
    )


@dataclass(frozen=True)
class Agenda:
    """Free spans, grouped by declared day. Compaction is bounded inside a day, never across."""

    days: tuple[tuple[int, ...], ...]
    kind: str
    receipt: Receipt | None = field(default=None, compare=False)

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

    if any(_field(row, _GAP_KEYS, "", required=False) is not _MISSING for _, row in rows):
        return _agenda_of_gaps(source, rows)
    return _agenda_of_appointments(source, rows, opening, closing)


def _agenda_of_gaps(source: Path, rows: list[tuple[int, dict[str, object]]]) -> Agenda:
    per_day: dict[str, list[int]] = {}
    for line, row in rows:
        where = f"{source}:row {line}"
        gap = _int(_field(row, _GAP_KEYS, f"{where} gap"), f"{where} gap_min")
        if gap < 0:
            raise InvalidInput(f"{where}: negative free span {gap}")
        date = _field(row, _DATE_KEYS, f"{where} fecha", required=False)
        per_day.setdefault("" if date is _MISSING else str(date), []).append(gap)
    days = tuple(tuple(per_day[key]) for key in sorted(per_day))
    # A free span is free time by definition: there is no row to cancel here, so a
    # status column is not read and the identity holds with zero cancellations.
    receipt = Receipt(source=source.name, kind="gaps", rows_read=len(rows), rows_active=len(rows))
    return Agenda(days=days, kind="gaps", receipt=receipt)


def _agenda_of_appointments(
    source: Path,
    rows: list[tuple[int, dict[str, object]]],
    opening: object,
    closing: object,
) -> Agenda:
    """Appointments minus cancellations, turned into free spans day by day.

    A cancelled or no-show row still declares the day's window and still has to be
    a valid interval -- it is a real record of a real day -- but it does not block:
    its span returns to the pool. Dropping it instead would be the same silence in
    the other direction, so it is counted and published.
    """
    global_open = None if opening is None else clock(opening, "--open")
    global_close = None if closing is None else clock(closing, "--close")
    windows: dict[str, tuple[int, int]] = {}
    spans: dict[str, list[tuple[int, int]]] = {}
    cancelled = 0
    for line, row in rows:
        where = f"{source}:row {line}"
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
        status = _field(row, _STATUS_KEYS, f"{where} estado", required=False)
        if status is not _MISSING and _fold(str(status)) in _CANCELLED:
            cancelled += 1
            continue
        spans.setdefault(key, []).append((start, end))

    days: list[tuple[int, ...]] = []
    for key in sorted(windows):
        day_open, day_close = windows[key]
        booked = sorted(spans.get(key, ()))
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
    receipt = Receipt(
        source=source.name,
        kind="appointments",
        rows_read=len(rows),
        rows_active=len(rows) - cancelled,
        rows_cancelled=cancelled,
    )
    return Agenda(days=tuple(days), kind="appointments", receipt=receipt)
