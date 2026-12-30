"""Experiment 4: cost of COSMOMINE against plain use of the same cipher."""

from __future__ import annotations

import os
import statistics
import time
import tracemalloc
from collections.abc import Callable
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM, ChaCha20Poly1305

from ..astro.mapping import MappingConfig, Selection, build_map
from ..crypto import envelope as env
from ..crypto.keys import generate_key, hkdf, key_from_passphrase
from ..service import Cosmomine


def timing(work: Callable[[], Any], repeats: int) -> dict[str, float]:
    work()  # warm-up, not counted
    ms = []
    for _ in range(repeats):
        start = time.perf_counter_ns()
        work()
        ms.append((time.perf_counter_ns() - start) / 1e6)
    ms.sort()
    return {"median_ms": statistics.median(ms), "p10_ms": ms[len(ms) // 10], "p90_ms": ms[(len(ms) * 9) // 10], "repeats": repeats}


def peak_bytes(work: Callable[[], Any]) -> int:
    tracemalloc.start()
    try:
        work()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def run(app: Cosmomine, cfg: dict[str, Any]) -> dict[str, Any]:
    p = cfg["performance"]
    n = p["repeats"]
    cat = app.catalogue(cfg["catalogue"])
    config = MappingConfig.for_catalogue(cat, cfg["epoch"], selection=Selection(count=cfg["count"]), quantum_exponent=cfg["quantum_exponent"])
    key = generate_key()
    celestial = build_map(cat, config)
    salt = os.urandom(32)

    maps = []
    for count in p["map_counts"]:
        c = MappingConfig.for_catalogue(cat, cfg["epoch"], selection=Selection(count=count))
        maps.append({"stars": count, **timing(lambda c=c: build_map(cat, c), n), "peak_bytes": peak_bytes(lambda c=c: build_map(cat, c))})  # type: ignore[misc]

    rows = []
    for suite, cipher in (("AES-256-GCM", AESGCM), ("ChaCha20-Poly1305", ChaCha20Poly1305)):
        for size in p["message_bytes"]:
            message = os.urandom(size)
            repeats = n if size <= 1048576 else max(5, n // 3)

            def baseline_encrypt(message: bytes = message, cipher: type[AESGCM] | type[ChaCha20Poly1305] = cipher) -> bytes:
                """Conventional construction: same HKDF, same random salt and nonce, no astronomy, no metadata."""
                s, nonce = os.urandom(32), os.urandom(12)
                k = hkdf(key.expose(), s, b"baseline")
                return s + nonce + cipher(k).encrypt(nonce, message, b"")

            def baseline_decrypt(data: bytes, cipher: type[AESGCM] | type[ChaCha20Poly1305] = cipher) -> bytes:
                return cipher(hkdf(key.expose(), data[:32], b"baseline")).decrypt(data[32:44], data[44:], b"")

            def full_encrypt(message: bytes = message, suite: str = suite) -> bytes:
                return app.encrypt(message, key, config, suite=suite)

            def sealed_encrypt(message: bytes = message, suite: str = suite) -> bytes:
                return env.seal(message, key, mapping=config.to_dict(), mapping_fingerprint=celestial.fingerprint, suite=suite)

            ours, base = full_encrypt(), baseline_encrypt()
            assert app.decrypt(ours, key, replay="off").content == message and baseline_decrypt(base) == message
            rows.append({
                "suite": suite, "message_bytes": size,
                "encrypt": timing(full_encrypt, repeats), "encrypt_map_ready": timing(sealed_encrypt, repeats),
                "decrypt": timing(lambda ours=ours: app.decrypt(ours, key, replay="off"), repeats),  # type: ignore[misc]
                "baseline_encrypt": timing(baseline_encrypt, repeats), "baseline_decrypt": timing(lambda base=base: baseline_decrypt(base), repeats),  # type: ignore[misc]
                "overhead_bytes": len(ours) - size, "baseline_overhead_bytes": len(base) - size,
                "peak_bytes_encrypt": peak_bytes(full_encrypt), "baseline_peak_bytes_encrypt": peak_bytes(baseline_encrypt),
            })  # fmt: skip
    return {
        "key_derivation": {
            "hkdf_sha256": timing(lambda: hkdf(key.expose(), salt, b"benchmark"), n * 10),
            "argon2id_64MiB_3_passes": timing(lambda: key_from_passphrase("benchmark passphrase", salt[:16]), max(5, n // 3)),
        },
        "mapping": maps,
        "messages": rows,
        "notes": [
            "The baseline uses the same library, cipher, HKDF, salt and nonce sizes, so the difference is the celestial map plus metadata handling.",
            "encrypt_map_ready excludes building the map, as when several messages share one configuration.",
            "peak_bytes counts Python-managed memory only; memory used inside OpenSSL is not included. Argon2id uses 64 MiB there by design.",
            "Times depend on the machine. Compare ratios, not absolute values.",
        ],
    }  # fmt: skip
