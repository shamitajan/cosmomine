"""Turn an external CSV table into a validated catalogue, with explicit units and conventions."""

from __future__ import annotations

from decimal import Decimal, localcontext
from typing import Any

from ..canonical import sha256_hex
from ..errors import CatalogueError
from .catalogue import FIELD_UNITS, FIELDS, Catalogue, Star, cell, make_star, read_rows
from .decimal_math import CONTEXT, sincos_deg
from .epoch import parse_epoch
from .units import convert

GAIA_COLUMNS = {**{f: f for f in FIELDS}, "mag": "phot_g_mean_mag"}
PM_CONVENTIONS = ("mu_alpha_star", "mu_alpha")


def ingest_csv(
    data: bytes,
    *,
    id: str,
    name: str,
    release: str,
    reference_epoch: str,
    kind: str = "user-supplied",
    provenance: dict[str, Any] | None = None,
    columns: dict[str, str] | None = None,
    units: dict[str, str] | None = None,
    pm_convention: str = "mu_alpha_star",
) -> Catalogue:
    """Ingest a CSV.

    columns maps canonical field -> column in the file (Gaia archive names by default).
    units gives the unit of any field that is not already canonical. pm_convention is
    'mu_alpha_star' if pmra already includes cos(dec), as in Gaia, else 'mu_alpha'.
    Any malformed record rejects the whole file; nothing is dropped silently.
    """
    columns = {**GAIA_COLUMNS, **(columns or {})}
    units = {**FIELD_UNITS, **(units or {})}
    if unknown := (set(columns) | set(units)) - set(FIELDS):
        raise CatalogueError(f"unknown field {sorted(unknown)[0]}")
    if pm_convention not in PM_CONVENTIONS:
        raise CatalogueError(f"proper-motion convention must be one of {', '.join(PM_CONVENTIONS)}")
    if parse_epoch(reference_epoch) and units != FIELD_UNITS:
        for f in FIELDS:  # refuse a bad unit even if every cell of that column is empty
            convert(Decimal(0), units[f], FIELD_UNITS[f], f)
    epoch = parse_epoch(reference_epoch)
    stars: list[Star] = []
    present: set[str] = set()
    for row in read_rows(data):
        if "source_id" not in row:
            raise CatalogueError("a source_id column is required")
        source = row["source_id"].strip()
        if "ref_epoch" in row and row["ref_epoch"].strip():
            if cell(row["ref_epoch"], "ref_epoch", source) != epoch:
                raise CatalogueError(f"source {source[:24]}: ref_epoch differs from the stated reference epoch")
        values: dict[str, Decimal | None] = {}
        for f in FIELDS:
            if columns[f] not in row:
                continue
            present.add(f)
            raw = cell(row[columns[f]], f, source)
            values[f] = None if raw is None else convert(raw, units[f], FIELD_UNITS[f], f)
        if pm_convention == "mu_alpha" and values.get("pmra") is not None and values.get("dec") is not None:
            with localcontext(CONTEXT):
                cos_dec = sincos_deg(values["dec"])[1]  # type: ignore[arg-type]
                for f in ("pmra", "pmra_error"):
                    v = values.get(f)
                    if v is not None:
                        values[f] = (v * cos_dec).quantize(Decimal("1e-12"))
        stars.append(make_star(source, values))
    info = dict(provenance or {})
    info["ingest"] = {
        "raw_file_sha256": sha256_hex(data),
        "columns_found": sorted(present),
        "units_declared": {f: units[f] for f in sorted(present) if units[f]},
        "pm_convention_declared": pm_convention,
    }
    return Catalogue(id=id, name=name, release=release, kind=kind, reference_epoch=reference_epoch,
                     stars=tuple(stars), provenance=info)  # fmt: skip
