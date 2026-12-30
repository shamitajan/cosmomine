"""Optional star-index representation of message bytes. A KEYLESS ENCODING, NOT ENCRYPTION.

Take the first 256 stars of the celestial map in map order. Rank them by their
x cell (ties by source_id); perm[j] is the rank of the j-th star. Byte b at
position i becomes perm[(b + i) mod 256]. Anyone with the public catalogue and
settings can undo this. It exists so that experiments can show exactly that.
The result is always encrypted with a standard cipher afterwards.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from ..errors import ValidationError

NONE = "none"
STAR_INDEX = "star-index-1"
REPRESENTATIONS = (NONE, STAR_INDEX)


def _table(ranking: Sequence[tuple[int, int]]) -> np.ndarray:
    if len(ranking) < 256:
        raise ValidationError("the star-index representation needs a map with at least 256 stars")
    first = list(ranking[:256])
    table = np.empty(256, dtype=np.uint8)
    for rank, j in enumerate(sorted(range(256), key=lambda i: first[i])):
        table[j] = rank
    return table


def _positions(n: int) -> np.ndarray:
    return np.resize(np.arange(256, dtype=np.uint8), n)


def encode(data: bytes, ranking: Sequence[tuple[int, int]]) -> bytes:
    """ranking holds (x cell, source_id) for each mapped star, in map order."""
    values = np.frombuffer(data, dtype=np.uint8) + _positions(len(data))
    return bytes(_table(ranking)[values].tobytes())


def decode(data: bytes, ranking: Sequence[tuple[int, int]]) -> bytes:
    inverse = np.empty(256, dtype=np.uint8)
    inverse[_table(ranking)] = np.arange(256, dtype=np.uint8)
    return bytes((inverse[np.frombuffer(data, dtype=np.uint8)] - _positions(len(data))).tobytes())
