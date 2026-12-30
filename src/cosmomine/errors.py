"""Structured errors. Messages must never contain secret material."""

from __future__ import annotations


class CosmomineError(Exception):
    """Base class. `code` is stable and safe to show to a user."""

    code = "error"


class ValidationError(CosmomineError):
    code = "invalid_input"


class CatalogueError(CosmomineError):
    code = "invalid_catalogue"


class CatalogueNotFound(CosmomineError):
    code = "catalogue_missing"


class CatalogueMismatch(CosmomineError):
    code = "catalogue_mismatch"


class MappingMismatch(CosmomineError):
    code = "mapping_mismatch"


class EnvelopeError(CosmomineError):
    code = "invalid_envelope"


class WrongKeyOrMetadata(CosmomineError):
    """The key commitment does not match: wrong secret, or altered metadata."""

    code = "wrong_key_or_metadata"


class AuthenticationFailed(CosmomineError):
    """The AEAD tag does not verify: ciphertext or metadata was altered."""

    code = "authentication_failed"


class ReplayDetected(CosmomineError):
    code = "replay_detected"


class KeyFormatError(CosmomineError):
    code = "invalid_key"
