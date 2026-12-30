"""Exact unit conversion to the canonical units: deg, mas, mas/yr, km/s, mag."""

from __future__ import annotations

from decimal import Decimal, localcontext

from ..errors import CatalogueError
from .decimal_math import CONTEXT

_FACTORS: dict[str, dict[str, Decimal]] = {
    "deg": {"deg": Decimal(1), "hourangle": Decimal(15)},
    "mas": {"mas": Decimal(1), "arcsec": Decimal(1000), "uas": Decimal("0.001")},
    "mas/yr": {"mas/yr": Decimal(1), "arcsec/yr": Decimal(1000), "uas/yr": Decimal("0.001"), "deg/yr": Decimal(3600000)},
    "km/s": {"km/s": Decimal(1), "m/s": Decimal("0.001")},
    "mag": {"mag": Decimal(1)},
    "": {"": Decimal(1)},
}


def allowed_units(canonical: str) -> list[str]:
    return list(_FACTORS[canonical])


def convert(value: Decimal, unit: str, canonical: str, field: str) -> Decimal:
    try:
        factor = _FACTORS[canonical][unit]
    except KeyError:
        raise CatalogueError(f"unit {unit!r} is not supported for {field}; use one of {', '.join(_FACTORS[canonical])}") from None
    if factor == 1:
        return value  # untouched: no digit is added or removed
    with localcontext(CONTEXT) as ctx:
        ctx.prec = 60
        return value * factor
