"""The bit sources compared in experiment 3, and what is known about each."""

from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..astro.catalogue import Catalogue
from ..astro.mapping import CelestialMap
from ..crypto.keys import combine
from ..errors import CatalogueError

PUBLIC = "public, deterministic"
OBSERVED = "real observations, published"
SYSTEM = "operating system"
MIXED = "operating system plus published observations"


@dataclass(frozen=True)
class Observation:
    meta: dict[str, Any]
    cadence: np.ndarray
    flux: np.ndarray
    error: np.ndarray


def load_observations(directory: Path) -> list[Observation]:
    out = []
    for path in sorted(directory.glob("*.json")):
        meta = json.loads(path.read_text("utf-8"))
        body = gzip.decompress(path.with_suffix(".csv.gz").read_bytes())
        if hashlib.sha256(body).hexdigest() != meta["csv_sha256"]:
            raise CatalogueError(f"observation file {path.stem} does not match its recorded SHA-256")
        rows = list(csv.reader(io.StringIO(body.decode("ascii"))))[1:]
        a = np.array(rows, dtype=float)
        out.append(Observation(meta, a[:, 0].astype(int), a[:, 1], a[:, 2]))
    return out


def catalogue_floats(catalogue: Catalogue) -> bytes:
    """The five astrometric values of every star as 64-bit floats, exactly as published."""
    names = ("ra", "dec", "parallax", "pmra", "pmdec")
    values = [float(s[n]) for s in catalogue.stars for n in names if s[n] is not None]  # type: ignore[arg-type]
    return np.array(values, dtype=">f8").tobytes()


def catalogue_errors(catalogue: Catalogue) -> bytes:
    """The published standard errors as 32-bit floats."""
    names = ("ra_error", "dec_error", "parallax_error", "pmra_error", "pmdec_error")
    values = [float(s[n]) for s in catalogue.stars for n in names if s[n] is not None]  # type: ignore[arg-type]
    return np.array(values, dtype=">f4").tobytes()


def map_cells(celestial: CelestialMap) -> bytes:
    return np.array([c for s in celestial.stars for c in s.cell], dtype=">i8").tobytes()


def hash_stream(seed: bytes, size: int) -> bytes:
    """SHA-256 in counter mode over a PUBLIC seed. Looks random, contains no secret."""
    blocks = (hashlib.sha256(seed + i.to_bytes(8, "big")).digest() for i in range(size // 32 + 1))
    return b"".join(blocks)[:size]


def quantised_flux(obs: Observation, steps_per_sigma: int = 4) -> np.ndarray:
    """Flux in integer steps of (median error / steps_per_sigma)."""
    steps: np.ndarray = np.floor(obs.flux / (np.median(obs.error) / steps_per_sigma)).astype(np.int64)
    return steps


def flux_low_bits(observations: list[Observation], bits: int = 2) -> np.ndarray:
    """The lowest `bits` bits of each quantised flux, as a bit array."""
    parts = []
    for obs in observations:
        q = quantised_flux(obs)
        parts.append(np.stack([(q >> b) & 1 for b in reversed(range(bits))], axis=1).reshape(-1))
    return np.concatenate(parts).astype(np.uint8)


def conditioned(raw: bytes, ratio: int = 2) -> bytes:
    """SHA-256 of consecutive blocks, `ratio` input bits per output bit."""
    step = 32 * ratio
    return b"".join(hashlib.sha256(raw[i : i + step]).digest() for i in range(0, len(raw) - step + 1, step))


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    kind: str
    credited_bits: str  # against an attacker who has every published file
    make: Callable[[int], bytes]  # size in bytes; finite sources ignore it and return what exists


def all_sources(catalogue: Catalogue, celestial: CelestialMap, observations: list[Observation]) -> list[Source]:
    raw_bits = flux_low_bits(observations)
    raw = np.packbits(raw_bits[: len(raw_bits) // 8 * 8]).tobytes()

    def combined(size: int) -> bytes:
        keys = (combine(os.urandom(32), raw + i.to_bytes(8, "big")) for i in range(size // 32 + 1))
        return b"".join(k.expose() for k in keys)[:size]

    zero = "0: anyone can recompute it from public files"
    return [
        Source("os_csprng", "Operating-system generator (os.urandom)", SYSTEM, "8 per byte, by the design of the operating system", os.urandom),
        Source("catalogue_values", "Gaia DR3 positions, motions and parallaxes", PUBLIC, zero, lambda n: catalogue_floats(catalogue)),
        Source("catalogue_errors", "Gaia DR3 published standard errors", PUBLIC, zero, lambda n: catalogue_errors(catalogue)),
        Source("map_cells", "Celestial map cells", PUBLIC, zero, lambda n: map_cells(celestial)),
        Source("map_hash_stream", "SHA-256 stream seeded by the public map fingerprint", PUBLIC, zero,
               lambda n: hash_stream(bytes.fromhex(celestial.fingerprint), n)),
        Source("tess_low_bits", "Low bits of real TESS brightness measurements", OBSERVED, zero, lambda n: raw),
        Source("tess_conditioned", "The same TESS bits after SHA-256", OBSERVED, zero, lambda n: conditioned(raw)),
        Source("combined", "Operating-system secret mixed with TESS bits (HKDF)", MIXED,
               "256 per 32-byte key, all from the operating system", combined),
    ]  # fmt: skip
