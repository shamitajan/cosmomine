"""Catalogue records, validation, canonical digest and the on-disk format.

A catalogue is a directory holding `catalogue.json` (public metadata) and
`records.csv` (canonical units, exact decimal text). Its digest covers the
release, frame, epoch and every record sorted by source_id, so the order of rows
in a file does not matter but any change of a digit does.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..canonical import canonical_json, decimal_text, parse_decimal
from ..errors import CatalogueError, ValidationError
from .epoch import parse_epoch

SCHEMA = "cosmomine-catalogue-1"
MAX_RECORDS = 200_000
MAX_CSV_BYTES = 200 * 1024 * 1024

_ASTROMETRY = ("ra", "dec", "parallax", "pmra", "pmdec")
CORRELATIONS = tuple(f"{a}_{b}_corr" for i, a in enumerate(_ASTROMETRY) for b in _ASTROMETRY[i + 1 :])
FIELD_UNITS: dict[str, str] = {
    "ra": "deg",
    "dec": "deg",
    "parallax": "mas",
    "pmra": "mas/yr",
    "pmdec": "mas/yr",
    "radial_velocity": "km/s",
    "mag": "mag",
    "ruwe": "",
    "ra_error": "mas",
    "dec_error": "mas",
    "parallax_error": "mas",
    "pmra_error": "mas/yr",
    "pmdec_error": "mas/yr",
    **{name: "" for name in CORRELATIONS},
}
FIELDS = tuple(FIELD_UNITS)
_ID = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
KINDS = ("real", "synthetic", "user-supplied")


@dataclass(frozen=True)
class Star:
    """One object. Angles in deg/mas, pmra already includes cos(dec). None means not measured."""

    source_id: int
    values: dict[str, Decimal | None]

    def __getitem__(self, name: str) -> Decimal | None:
        return self.values.get(name)

    def line(self) -> str:
        cells = [str(self.source_id)]
        cells += ["" if (v := self.values.get(f)) is None else decimal_text(v) for f in FIELDS]
        return ",".join(cells)


def make_star(source_id: str, values: dict[str, Decimal | None]) -> Star:
    """Validate one record in canonical units. Raises CatalogueError with the reason."""
    if not re.fullmatch(r"[0-9]{1,19}", source_id) or int(source_id) >= 2**63:
        raise CatalogueError("source_id must be a non-negative 64-bit integer")
    where = f"source {source_id}"
    if unknown := set(values) - set(FIELDS):
        raise CatalogueError(f"{where}: unknown field {sorted(unknown)[0]}")
    ra, dec = values.get("ra"), values.get("dec")
    if ra is None or dec is None:
        raise CatalogueError(f"{where}: ra and dec are required")
    if not 0 <= ra < 360:
        raise CatalogueError(f"{where}: ra must be from 0 up to but not including 360 deg")
    if not -90 <= dec <= 90:
        raise CatalogueError(f"{where}: dec must be from -90 to 90 deg")
    if (values.get("pmra") is None) != (values.get("pmdec") is None):
        raise CatalogueError(f"{where}: pmra and pmdec must both be present or both be absent")
    for name, limit in (("pmra", 20000), ("pmdec", 20000), ("parallax", 2000), ("radial_velocity", 3000), ("mag", 40)):
        v = values.get(name)
        if v is not None and abs(v) > limit:
            raise CatalogueError(f"{where}: {name} is outside the plausible range of +/-{limit}")
    for name in FIELDS:
        v = values.get(name)
        if v is None:
            continue
        if name.endswith("_error") and v <= 0:
            raise CatalogueError(f"{where}: {name} must be positive")
        if name.endswith("_corr") and abs(v) > 1:
            raise CatalogueError(f"{where}: {name} must be from -1 to 1")
    return Star(int(source_id), {f: values.get(f) for f in FIELDS})


@dataclass(frozen=True)
class Catalogue:
    id: str
    name: str
    release: str
    kind: str
    reference_epoch: str
    stars: tuple[Star, ...]
    provenance: dict[str, Any] = field(default_factory=dict)
    frame: str = "ICRS"
    time_scale: str = "TCB"

    def __post_init__(self) -> None:
        if not _ID.fullmatch(self.id):
            raise CatalogueError("catalogue id must be lower-case letters, digits, dot, dash or underscore")
        if self.kind not in KINDS:
            raise CatalogueError(f"catalogue kind must be one of {', '.join(KINDS)}")
        if self.frame != "ICRS":
            raise CatalogueError("only ICRS coordinates are supported; convert the data first")
        if self.time_scale != "TCB":
            raise CatalogueError("reference epochs must be Julian years in TCB")
        if not (0 < len(self.release) <= 100 and self.release.isprintable()):
            raise CatalogueError("catalogue release must be 1 to 100 printable characters")
        if not (0 < len(self.name) <= 200 and self.name.isprintable()):
            raise CatalogueError("catalogue name must be 1 to 200 printable characters")
        object.__setattr__(self, "reference_epoch", decimal_text(parse_epoch(self.reference_epoch)))
        if not 0 < len(self.stars) <= MAX_RECORDS:
            raise CatalogueError(f"a catalogue needs from 1 to {MAX_RECORDS} records")
        ordered = tuple(sorted(self.stars, key=lambda s: s.source_id))
        for a, b in zip(ordered, ordered[1:]):
            if a.source_id == b.source_id:
                raise CatalogueError(f"source {a.source_id} appears more than once")
        object.__setattr__(self, "stars", ordered)
        object.__setattr__(self, "_digest", self._compute_digest())

    def _compute_digest(self) -> str:
        head = {
            "schema": SCHEMA,
            "id": self.id,
            "release": self.release,
            "frame": self.frame,
            "time_scale": self.time_scale,
            "reference_epoch": self.reference_epoch,
            "fields": ["source_id", *FIELDS],
            "units": FIELD_UNITS,
        }
        h = hashlib.sha256(canonical_json(head) + b"\n")
        for star in self.stars:
            h.update(star.line().encode("ascii") + b"\n")
        return h.hexdigest()

    @property
    def sha256(self) -> str:
        return self._digest  # type: ignore[attr-defined, no-any-return]

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "release": self.release,
            "kind": self.kind,
            "frame": self.frame,
            "time_scale": self.time_scale,
            "reference_epoch": self.reference_epoch,
            "records": len(self.stars),
            "sha256": self.sha256,
            "units": FIELD_UNITS,
            "provenance": self.provenance,
        }


def save(catalogue: Catalogue, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    body = ",".join(("source_id", *FIELDS)) + "\n" + "".join(s.line() + "\n" for s in catalogue.stars)
    (directory / "records.csv").write_bytes(body.encode("ascii"))
    text = json.dumps(catalogue.summary(), indent=2, ensure_ascii=False) + "\n"
    (directory / "catalogue.json").write_bytes(text.encode("utf-8"))


def read_rows(data: bytes) -> Iterable[dict[str, str]]:
    if len(data) > MAX_CSV_BYTES:
        raise CatalogueError("the file is too large")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise CatalogueError("the file is not UTF-8 text") from exc
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        header = [h.strip() for h in next(reader)]
        if len(set(header)) != len(header):
            raise CatalogueError("a column name appears more than once")
        for number, row in enumerate(reader, start=2):
            if not row:
                continue
            if len(row) != len(header):
                raise CatalogueError(f"line {number} has {len(row)} cells, expected {len(header)}")
            yield dict(zip(header, row))
    except StopIteration:
        raise CatalogueError("the file is empty") from None
    except csv.Error as exc:
        raise CatalogueError("the file is not valid CSV") from exc


def cell(text: str, name: str, source: str) -> Decimal | None:
    if text.strip() in ("", "null", "NULL", "nan", "NaN"):
        return None
    try:
        return parse_decimal(text, name)
    except ValidationError as exc:
        raise CatalogueError(f"source {source[:24]}: {exc}") from exc


def load(directory: Path) -> Catalogue:
    """Read a stored catalogue and check that its recorded digest still matches its content."""
    try:
        meta = json.loads((directory / "catalogue.json").read_text("utf-8"))
        rows = list(read_rows((directory / "records.csv").read_bytes()))
        stars = tuple(make_star(r["source_id"], {f: cell(r[f], f, r["source_id"]) for f in FIELDS}) for r in rows)
        catalogue = Catalogue(
            id=meta["id"], name=meta["name"], release=meta["release"], kind=meta["kind"],
            reference_epoch=meta["reference_epoch"], stars=stars, provenance=meta["provenance"],
            frame=meta["frame"], time_scale=meta["time_scale"],
        )  # fmt: skip
        recorded = meta["sha256"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise CatalogueError(f"catalogue {directory.name} is incomplete or unreadable") from exc
    if recorded != catalogue.sha256:
        raise CatalogueError(f"catalogue {directory.name} does not match its recorded SHA-256; it was altered")
    return catalogue
