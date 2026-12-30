"""Canonical byte encodings. Everything that is hashed or authenticated goes through here."""

from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .errors import ValidationError

_NUMBER = re.compile(r"[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d{1,3})?")
MAX_DIGITS = 40


def parse_decimal(text: str, what: str = "number") -> Decimal:
    """Parse a finite decimal exactly. Rejects NaN, infinity, and over-long input."""
    text = text.strip()
    if len(text) > 64 or not _NUMBER.fullmatch(text) or not text.isascii():
        raise ValidationError(f"{what} is not a plain finite number")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:  # pragma: no cover - the regex already excludes this
        raise ValidationError(f"{what} is not a plain finite number") from exc
    if len(value.as_tuple().digits) > MAX_DIGITS or abs(value.adjusted()) > 40:
        raise ValidationError(f"{what} has too many digits or is out of range")
    return value


def decimal_text(value: Decimal) -> str:
    """One text form per numeric value: fixed point, no exponent, no trailing zeros, no -0.

    1.50 and 1.5 are the same number and give the same text. No digit is ever rounded.
    """
    if not value.is_finite():
        raise ValidationError("only finite numbers can be serialised")
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "0", "") else text


def _check(value: Any) -> None:
    if value is None or isinstance(value, (bool, int, str)):
        return
    if isinstance(value, list):
        for item in value:
            _check(item)
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValidationError("canonical JSON keys must be strings")
            _check(item)
        return
    raise ValidationError(f"canonical JSON does not allow {type(value).__name__}")


def canonical_json(value: Any) -> bytes:
    """Sorted keys, no whitespace, ASCII escapes. Floats are refused on purpose."""
    _check(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def strict_json(data: bytes) -> Any:
    """Parse JSON, refusing duplicate keys, floats and NaN."""

    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, item in items:
            if key in out:
                raise ValidationError("duplicate key in JSON")
            out[key] = item
        return out

    def refuse(_: str) -> Any:
        raise ValidationError("non-integer numbers must be written as strings")

    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=pairs, parse_float=refuse, parse_constant=refuse)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        raise ValidationError("not valid JSON") from exc


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def length_prefixed(*parts: bytes) -> bytes:
    """Unambiguous concatenation: each part is preceded by its 8-byte big-endian length."""
    return b"".join(len(p).to_bytes(8, "big") + p for p in parts)
