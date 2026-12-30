from decimal import Decimal

import pytest

from cosmomine.canonical import canonical_json, decimal_text, length_prefixed, parse_decimal, strict_json
from cosmomine.errors import ValidationError


@pytest.mark.parametrize(
    ("text", "expected"), [("1.50", "1.5"), ("-0.0", "0"), ("1e2", "100"), ("0.000001230", "0.00000123"), ("41.553376110637814", "41.553376110637814"), ("100", "100")]
)
def test_one_text_per_number(text, expected):
    assert decimal_text(parse_decimal(text)) == expected


def test_no_digit_is_lost():
    digits = "0." + "1234567890" * 3 + "12345678"
    assert decimal_text(parse_decimal(digits)) == digits


@pytest.mark.parametrize("text", ["", "nan", "inf", "-Infinity", "1_000", "0x10", "1,5", "٣", "1e9999", "1" * 65, "9" * 41, "1 2"])
def test_bad_numbers_are_refused(text):
    with pytest.raises(ValidationError):
        parse_decimal(text)


def test_canonical_json():
    assert canonical_json({"b": [1, None], "a": "é"}) == b'{"a":"\\u00e9","b":[1,null]}'
    for bad in (1.5, {1: 2}, Decimal(1), {"a": {"b": 0.1}}):
        with pytest.raises(ValidationError):
            canonical_json(bad)


@pytest.mark.parametrize("data", [b'{"a":1,"a":2}', b'{"a":1.0}', b'{"a":NaN}', b"{", b"\xff", b"[" * 100000])
def test_strict_json_refuses(data):
    with pytest.raises(ValidationError):
        strict_json(data)


def test_length_prefix_is_unambiguous():
    assert length_prefixed(b"ab", b"c") != length_prefixed(b"a", b"bc")
