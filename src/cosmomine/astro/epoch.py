"""Epoch handling. Every epoch is a Julian year in TCB, written as a decimal string.

Julian year = 2000 + (JD - 2451545.0) / 365.25. TCB and civil time (UTC) differ by
about a minute, which moves even a 10 arcsec/yr star by about 0.02 mas. The calendar
helper below ignores that difference and says so; the mapping itself never uses it.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, localcontext

from ..canonical import decimal_text, parse_decimal
from ..errors import ValidationError
from .decimal_math import CONTEXT

MIN_EPOCH, MAX_EPOCH = Decimal(1800), Decimal(2200)
MAX_PLACES = 8


def parse_epoch(text: str) -> Decimal:
    """Accepts '2016', '2016.0' or 'J2016.0'. Refuses Besselian (B1950) and Julian-date forms."""
    if not isinstance(text, str):
        raise ValidationError("epoch must be text such as 2016.0")
    raw = text.strip()
    if raw[:1] in ("B", "b"):
        raise ValidationError("Besselian epochs are not supported; give a Julian year such as 2016.0")
    if raw[:1] in ("J", "j"):
        raw = raw[1:]
    value = parse_decimal(raw, "epoch")
    if not MIN_EPOCH <= value <= MAX_EPOCH:
        raise ValidationError(f"epoch must be a Julian year from {MIN_EPOCH} to {MAX_EPOCH}")
    if len(decimal_text(value).partition(".")[2]) > MAX_PLACES:
        raise ValidationError(f"epoch may have at most {MAX_PLACES} decimal places")
    return value


def epoch_text(value: Decimal) -> str:
    return decimal_text(value)


def julian_year_from_utc(moment: datetime) -> str:
    """Convenience for the interface: a UTC instant as a Julian year with 6 places (about 32 s)."""
    if moment.tzinfo is None:
        raise ValidationError("a time zone is required")
    delta = moment.astimezone(UTC) - datetime(2000, 1, 1, 12, tzinfo=UTC)
    with localcontext(CONTEXT):
        days = Decimal(delta.days) + Decimal(delta.seconds) / 86400
        return decimal_text((2000 + days / Decimal("365.25")).quantize(Decimal("0.000001")))
