"""Secret keys: generation from the operating system, text form, passphrase derivation, protected files."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import unicodedata
from dataclasses import dataclass, field
from typing import Any

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from ..canonical import canonical_json, length_prefixed, strict_json
from ..errors import KeyFormatError, ValidationError, WrongKeyOrMetadata

KEY_BYTES = 32
PREFIX = "cosmokey1_"
MIN_PASSPHRASE = 12
# RFC 9106, section 4, second recommended option: 3 passes, 64 MiB, 4 lanes.
ARGON2 = {"name": "argon2id", "memory_kib": 65536, "iterations": 3, "lanes": 4}


@dataclass(frozen=True)
class SecretKey:
    """32 secret bytes. repr() and str() never show them."""

    _raw: bytes = field(repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self._raw, bytes) or len(self._raw) != KEY_BYTES:
            raise KeyFormatError("a secret key must be exactly 32 bytes")

    def __str__(self) -> str:
        return "SecretKey(hidden)"

    def __reduce__(self) -> Any:
        raise TypeError("secret keys cannot be pickled")

    def expose(self) -> bytes:
        return self._raw

    @property
    def key_id(self) -> str:
        """Short label for telling keys apart. Shown locally; never written into a message."""
        return hkdf(self._raw, b"", b"cosmomine/v1/key-id", 6).hex()

    def to_text(self) -> str:
        check = hashlib.sha256(PREFIX.encode() + self._raw).digest()[:4]
        return PREFIX + base64.urlsafe_b64encode(self._raw + check).decode().rstrip("=")

    @classmethod
    def from_text(cls, text: str) -> SecretKey:
        if not isinstance(text, str) or not text.strip().startswith(PREFIX):
            raise KeyFormatError(f"a secret key starts with {PREFIX}")
        body = text.strip()[len(PREFIX) :]
        try:
            data = base64.b64decode(body + "=" * (-len(body) % 4), altchars=b"-_", validate=True)
        except ValueError:
            raise KeyFormatError("the secret key is not readable; check that all of it was copied") from None
        raw, check = data[:KEY_BYTES], data[KEY_BYTES:]
        if len(data) != KEY_BYTES + 4 or hashlib.sha256(PREFIX.encode() + raw).digest()[:4] != check:
            raise KeyFormatError("the secret key has a typing or copying mistake")
        return cls(raw)


def hkdf(ikm: bytes, salt: bytes, info: bytes, length: int = KEY_BYTES) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(ikm)


def generate_key() -> SecretKey:
    """32 bytes from the operating system's cryptographic generator. This is the normal way."""
    return SecretKey(os.urandom(KEY_BYTES))


def generate_key_with_observations(observations: bytes) -> SecretKey:
    """EXPERIMENTAL. Mix observational bytes into a fresh operating-system secret.

    The 32 operating-system bytes are always present in full and alone carry the
    credited strength (256 bits). The observational bytes are credited with 0 bits.
    """
    if not observations:
        raise ValidationError("no observational data was given")
    return combine(os.urandom(KEY_BYTES), observations)


def combine(os_random: bytes, observations: bytes) -> SecretKey:
    """Deterministic core of the mixing step, separate so that experiments can test it."""
    if len(os_random) != KEY_BYTES:
        raise ValidationError("32 operating-system random bytes are required")
    return SecretKey(hkdf(length_prefixed(os_random, observations), b"cosmomine/v1/combine", b"cosmomine/v1/master-key"))


def check_passphrase(passphrase: str) -> None:
    if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE:
        raise ValidationError(f"a passphrase must have at least {MIN_PASSPHRASE} characters")
    if len(passphrase) > 1024:
        raise ValidationError("the passphrase is too long")


def key_from_passphrase(passphrase: str, salt: bytes) -> SecretKey:
    """Argon2id with fixed parameters, so a hostile file cannot ask for huge memory or a weak setting."""
    if not isinstance(passphrase, str) or not passphrase or len(passphrase) > 1024:
        raise KeyFormatError("a passphrase of at most 1024 characters is required")
    kdf = Argon2id(salt=salt, length=KEY_BYTES, iterations=ARGON2["iterations"], lanes=ARGON2["lanes"],  # type: ignore[arg-type]
                   memory_cost=ARGON2["memory_kib"])  # type: ignore[arg-type]  # fmt: skip
    # NFC: the same accented letter can be typed as different code points on different systems.
    return SecretKey(kdf.derive(unicodedata.normalize("NFC", passphrase).encode("utf-8")))


def protect_key(key: SecretKey, passphrase: str) -> bytes:
    """An encrypted key file (Argon2id, then AES-256-GCM)."""
    check_passphrase(passphrase)
    salt, nonce = os.urandom(16), os.urandom(12)
    head: dict[str, Any] = {"format": "cosmomine-key-1", "kdf": dict(ARGON2), "salt": salt.hex(), "nonce": nonce.hex()}
    sealed = AESGCM(key_from_passphrase(passphrase, salt).expose()).encrypt(nonce, key.expose(), canonical_json(head))
    return json.dumps({**head, "sealed": sealed.hex()}, indent=2).encode() + b"\n"


def unprotect_key(data: bytes, passphrase: str) -> SecretKey:
    try:
        doc = strict_json(data)
        sealed, salt, nonce = (bytes.fromhex(doc[k]) for k in ("sealed", "salt", "nonce"))
        head = {k: doc[k] for k in ("format", "kdf", "salt", "nonce")}
        if len(doc) != 5 or head["format"] != "cosmomine-key-1" or head["kdf"] != ARGON2 or (len(salt), len(nonce)) != (16, 12):
            raise KeyFormatError("this is not a supported COSMOMINE key file")
    except (ValidationError, KeyError, TypeError, ValueError):
        raise KeyFormatError("this is not a supported COSMOMINE key file") from None
    try:
        return SecretKey(AESGCM(key_from_passphrase(passphrase, salt).expose()).decrypt(nonce, sealed, canonical_json(head)))
    except InvalidTag:
        raise WrongKeyOrMetadata("wrong passphrase, or the key file was altered") from None
