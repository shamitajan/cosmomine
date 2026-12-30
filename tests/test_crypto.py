import os
import pickle

import numpy as np
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from cosmomine.canonical import canonical_json, length_prefixed
from cosmomine.crypto import envelope as env
from cosmomine.crypto import keys, representation
from cosmomine.crypto.keys import SecretKey
from cosmomine.crypto.replay import ReplayStore
from cosmomine.errors import EnvelopeError, KeyFormatError, ValidationError, WrongKeyOrMetadata

FP = "ab" * 32
MAP = {"any": "public object"}


def test_hkdf_matches_rfc_5869_case_1():
    okm = keys.hkdf(bytes([11] * 22), bytes(range(13)), bytes(range(0xF0, 0xFA)), 42)
    assert okm.hex() == "3cb25f25faacd57a90434f64d0362f2a2d2d0a90cf1a5a4c5db02d56ecc4c5bf34007208d5b887185865"


def test_key_text_round_trip_and_typing_mistakes(key):
    text = key.to_text()
    assert SecretKey.from_text(f"  {text}\n") == key
    for bad in (text[:-1], text[:12] + ("A" if text[12] != "A" else "B") + text[13:], text + "A", "x" + text, "", "cosmokey1_", "cosmokey1_é", None):
        with pytest.raises(KeyFormatError) as e:
            SecretKey.from_text(bad)
        assert text[12:30] not in str(e.value)


def test_key_never_shows_itself(key):
    for shown in (repr(key), str(key), f"{key}", repr([key])):
        assert key.expose().hex() not in shown
        assert key.to_text() not in shown
        assert repr(key.expose()) not in shown
    with pytest.raises(TypeError):
        pickle.dumps(key)


def test_generated_keys_come_from_the_operating_system(monkeypatch):
    monkeypatch.setattr(keys.os, "urandom", lambda n: b"\x07" * n)
    assert keys.generate_key().expose() == b"\x07" * 32


def test_mixing_keeps_the_system_secret_in_charge():
    a, b = os.urandom(32), os.urandom(32)
    assert keys.combine(a, b"public") != keys.combine(b, b"public")
    assert keys.combine(a, b"public") != keys.combine(a, b"other")
    assert keys.combine(a, b"public") == keys.combine(a, b"public")
    for bad in (b"", b"short"):
        with pytest.raises(ValidationError):
            keys.combine(bad, b"public")
    with pytest.raises(ValidationError):
        keys.generate_key_with_observations(b"")


def test_protected_key_file(key):
    data = keys.protect_key(key, "a long passphrase")
    assert key.expose().hex().encode() not in data
    assert keys.unprotect_key(data, "a long passphrase") == key
    with pytest.raises(WrongKeyOrMetadata):
        keys.unprotect_key(data, "another passphrase")
    with pytest.raises(KeyFormatError):
        keys.unprotect_key(data.replace(b"65536", b"8"), "a long passphrase")
    for junk in (b"", b"{}", b"[1]", b"\xff"):
        with pytest.raises(KeyFormatError):
            keys.unprotect_key(junk, "a long passphrase")
    with pytest.raises(ValidationError):
        keys.protect_key(key, "short")


@pytest.mark.parametrize("suite", list(env.SUITES))
@pytest.mark.parametrize("size", [0, 1, 1000])
def test_seal_and_open(key, suite, size):
    message = os.urandom(size)
    e = env.parse(env.seal(message, key, mapping=MAP, mapping_fingerprint=FP, suite=suite))
    assert env.open_sealed(e, key, FP) == message
    assert len(e.ciphertext) == size + 16


def test_the_documented_construction_is_what_the_code_does(key):
    """Rebuild a message by hand from docs/CRYPTO_SPEC.md, using the library directly."""
    e = env.parse(env.seal(b"hello", key, mapping=MAP, mapping_fingerprint=FP))
    h, salt = e.header, bytes.fromhex(e.header["salt"])
    info = length_prefixed(b"cosmomine/v1/aead-key", b"AES-256-GCM", bytes.fromhex(FP))
    plain = AESGCM(keys.hkdf(key.expose(), salt, info)).decrypt(
        bytes.fromhex(h["nonce"]), e.ciphertext, b"COSMO1\n" + len(canonical_json(h)).to_bytes(4, "big") + canonical_json(h)
    )
    assert plain == b"hello"


def test_wrong_secret_or_other_map(key):
    e = env.parse(env.seal(b"x", key, mapping=MAP, mapping_fingerprint=FP))
    with pytest.raises(WrongKeyOrMetadata):
        env.open_sealed(e, keys.generate_key(), FP)
    with pytest.raises(WrongKeyOrMetadata):
        env.open_sealed(e, key, "cd" * 32)
    with pytest.raises(KeyFormatError):
        env.open_sealed(e, "a passphrase of some length", FP)


def test_passphrase_messages():
    data = env.seal(b"x", "correct horse battery", mapping=MAP, mapping_fingerprint=FP)
    e = env.parse(data)
    assert env.open_sealed(e, "correct horse battery", FP) == b"x"
    with pytest.raises(WrongKeyOrMetadata):
        env.open_sealed(e, "incorrect horse battery", FP)
    with pytest.raises(KeyFormatError):
        env.open_sealed(e, keys.generate_key(), FP)
    with pytest.raises(ValidationError):
        env.seal(b"x", "short", mapping=MAP, mapping_fingerprint=FP)


def test_passphrase_accents_match_across_systems():
    assert keys.key_from_passphrase("cafe\u0301 observatory", bytes(16)) == keys.key_from_passphrase("caf\u00e9 observatory", bytes(16))


def test_hostile_argon2_settings_are_refused_before_any_work():
    data = env.seal(b"x", "correct horse battery", mapping=MAP, mapping_fingerprint=FP)
    with pytest.raises(EnvelopeError):
        env.parse(data.replace(b'"memory_kib":65536', b'"memory_kib":99999'))


@pytest.mark.parametrize(
    "data", [b"", b"COSMO1\n", b"COSMO1\n\xff\xff\xff\xff" + b"x" * 100, b"PK\x03\x04" * 10, b"COSMO1\n\0\0\0\x02{}" + b"x" * 16, b"COSMO1\n\0\0\0\x04null" + b"x" * 16]
)
def test_junk_files(data):
    with pytest.raises(EnvelopeError):
        env.parse(data)


def test_metadata_must_be_canonical(key):
    e = env.parse(env.seal(b"x", key, mapping=MAP, mapping_fingerprint=FP))
    body = canonical_json(e.header).replace(b'","', b'", "', 1)
    with pytest.raises(EnvelopeError, match="canonical"):
        env.parse(env.MAGIC + len(body).to_bytes(4, "big") + body + e.ciphertext)


def test_every_message_is_fresh(key):
    headers = [env.parse(env.seal(b"same", key, mapping=MAP, mapping_fingerprint=FP)).header for _ in range(500)]
    for name in ("salt", "nonce", "message_id", "commitment"):
        assert len({h[name] for h in headers}) == 500


def test_star_index_representation_is_reversible_without_a_key():
    ranking = [(int(v), i) for i, v in enumerate(np.random.default_rng(1).integers(-(10**9), 10**9, 300))]
    data = bytes(range(256)) * 5 + b"tail"
    encoded = representation.encode(data, ranking)
    assert encoded != data
    assert len(encoded) == len(data)
    assert representation.decode(encoded, ranking) == data
    assert representation.encode(b"", ranking) == b""
    with pytest.raises(ValidationError):
        representation.encode(data, ranking[:255])


def test_replay_store(tmp_path):
    store = ReplayStore(tmp_path / "r.sqlite3")
    assert store.register("a") is None
    assert ReplayStore(tmp_path / "r.sqlite3").register("a")
    assert store.register("b") is None
    assert store.count() == 2
