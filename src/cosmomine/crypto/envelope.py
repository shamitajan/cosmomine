"""The message format and the encryption engine. Normative description: docs/CRYPTO_SPEC.md.

    file = "COSMO1\\n" || uint32_be(len(header)) || header || ciphertext-with-tag

`header` is canonical JSON and is public. Every byte before the ciphertext is
authenticated as AEAD associated data. This module knows nothing about astronomy:
it receives the mapping configuration as an opaque public object plus a 32-byte
fingerprint.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import constant_time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

from ..canonical import canonical_json, length_prefixed, sha256_hex, strict_json
from ..errors import AuthenticationFailed, EnvelopeError, KeyFormatError, ValidationError, WrongKeyOrMetadata
from .keys import ARGON2, SecretKey, check_passphrase, hkdf, key_from_passphrase
from .representation import REPRESENTATIONS

MAGIC = b"COSMO1\n"
FORMAT = "cosmomine-envelope-1"
SUITES: dict[str, type[AESGCM] | type[ChaCha20Poly1305]] = {"AES-256-GCM": AESGCM, "ChaCha20-Poly1305": ChaCha20Poly1305}
MAX_HEADER = 64 * 1024
MAX_MESSAGE = 1024**3
TAG_BYTES = 16
_HEX = re.compile(r"[0-9a-f]+")
_FIELDS = {"format", "suite", "kdf", "passphrase", "salt", "nonce", "commitment", "message_id", "created_utc",
           "representation", "mapping", "mapping_fingerprint"}  # fmt: skip


@dataclass(frozen=True)
class Envelope:
    header: dict[str, Any]
    prefix: bytes  # everything before the ciphertext; the associated data
    ciphertext: bytes

    @property
    def digest(self) -> str:
        return sha256_hex(self.prefix + self.ciphertext)


def _derive(master: SecretKey, salt: bytes, suite: str, fingerprint: str) -> tuple[bytes, bytes]:
    """Two independent HKDF outputs: the AEAD key and a public commitment to (key, salt, context)."""
    context = (suite.encode(), bytes.fromhex(fingerprint))
    key = hkdf(master.expose(), salt, length_prefixed(b"cosmomine/v1/aead-key", *context))
    commitment = hkdf(master.expose(), salt, length_prefixed(b"cosmomine/v1/key-commitment", *context))
    return key, commitment


def _master(secret: SecretKey | str, header: dict[str, Any]) -> SecretKey:
    wants = header["passphrase"]
    if isinstance(secret, SecretKey):
        if wants is not None:
            raise KeyFormatError("this message was encrypted with a passphrase, not a key")
        return secret
    if wants is None:
        raise KeyFormatError("this message was encrypted with a key, not a passphrase")
    return key_from_passphrase(secret, bytes.fromhex(wants["salt"]))


def seal(
    plaintext: bytes,
    secret: SecretKey | str,
    *,
    mapping: dict[str, Any],
    mapping_fingerprint: str,
    suite: str = "AES-256-GCM",
    representation: str = "none",
    now: datetime | None = None,
) -> bytes:
    """Encrypt. A new 256-bit salt gives every message its own AEAD key; the nonce is random as well."""
    if suite not in SUITES:
        raise ValidationError(f"the cipher must be one of {', '.join(SUITES)}")
    if len(plaintext) > MAX_MESSAGE:
        raise ValidationError("the message is larger than 1 GiB")
    if isinstance(secret, str):
        check_passphrase(secret)
    salt, nonce = os.urandom(32), os.urandom(12)
    header: dict[str, Any] = {
        "format": FORMAT,
        "suite": suite,
        "kdf": "HKDF-SHA-256",
        "passphrase": None if isinstance(secret, SecretKey) else {**ARGON2, "salt": os.urandom(16).hex()},
        "salt": salt.hex(),
        "nonce": nonce.hex(),
        "commitment": "",
        "message_id": os.urandom(16).hex(),
        "created_utc": (now or datetime.now(UTC)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "representation": representation,
        "mapping": mapping,
        "mapping_fingerprint": mapping_fingerprint,
    }
    key, commitment = _derive(_master(secret, header), salt, suite, mapping_fingerprint)
    header["commitment"] = commitment.hex()
    _validate(header)
    body = canonical_json(header)
    if len(body) > MAX_HEADER:
        raise ValidationError("the public metadata is too large")
    prefix = MAGIC + len(body).to_bytes(4, "big") + body
    return prefix + SUITES[suite](key).encrypt(nonce, plaintext, prefix)


def _validate(h: Any) -> None:
    def hexa(value: Any, size: int) -> bool:
        return isinstance(value, str) and len(value) == 2 * size and _HEX.fullmatch(value) is not None

    if not isinstance(h, dict) or set(h) != _FIELDS or h["format"] != FORMAT:
        raise EnvelopeError("the public metadata has missing or unknown entries")
    p = h["passphrase"]
    if p is not None and not (isinstance(p, dict) and hexa(p.get("salt"), 16) and {k: v for k, v in p.items() if k != "salt"} == ARGON2):
        raise EnvelopeError("the passphrase settings are not supported")
    ok = (
        isinstance(h["suite"], str) and h["suite"] in SUITES
        and h["kdf"] == "HKDF-SHA-256"
        and hexa(h["salt"], 32) and hexa(h["nonce"], 12) and hexa(h["commitment"], 32)
        and hexa(h["message_id"], 16) and hexa(h["mapping_fingerprint"], 32)
        and h["representation"] in REPRESENTATIONS
        and isinstance(h["mapping"], dict) and isinstance(h["created_utc"], str)
    )  # fmt: skip
    try:
        datetime.strptime(h["created_utc"], "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise EnvelopeError("the public metadata is malformed")


def parse(data: bytes) -> Envelope:
    """Read the public part. Nothing returned here is authenticated until `open_sealed` succeeds."""
    start = len(MAGIC) + 4
    if not data.startswith(MAGIC) or len(data) < start:
        raise EnvelopeError("this is not a COSMOMINE message file")
    size = int.from_bytes(data[len(MAGIC) : start], "big")
    if not 2 <= size <= MAX_HEADER or len(data) < start + size + TAG_BYTES:
        raise EnvelopeError("the message file is truncated or damaged")
    body = data[start : start + size]
    try:
        header = strict_json(body)
        canonical = canonical_json(header) == body
    except ValidationError:
        raise EnvelopeError("the public metadata is not valid") from None
    if not canonical:
        raise EnvelopeError("the public metadata is not in canonical form")
    _validate(header)
    return Envelope(header, data[: start + size], data[start + size :])


def open_sealed(envelope: Envelope, secret: SecretKey | str, recomputed_fingerprint: str) -> bytes:
    """Decrypt with the fingerprint that the receiver computed from its own catalogue."""
    h = envelope.header
    master = _master(secret, h)
    key, commitment = _derive(master, bytes.fromhex(h["salt"]), h["suite"], recomputed_fingerprint)
    if not constant_time.bytes_eq(commitment, bytes.fromhex(h["commitment"])):
        raise WrongKeyOrMetadata("the secret is wrong, or the message's metadata was altered")
    try:
        return SUITES[h["suite"]](key).decrypt(bytes.fromhex(h["nonce"]), envelope.ciphertext, envelope.prefix)
    except InvalidTag:
        raise AuthenticationFailed("the message or its metadata was altered; nothing was decrypted") from None
