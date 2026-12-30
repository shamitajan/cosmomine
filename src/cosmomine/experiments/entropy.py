"""Experiment 3: what do the sources look like statistically, and what are they worth as secrets?"""

from __future__ import annotations

import hashlib
import math
import time
from decimal import Decimal
from typing import Any

import numpy as np

from ..astro.catalogue import CORRELATIONS, Catalogue
from ..astro.mapping import MappingConfig, Selection, build_map
from ..entropy import sources as src
from ..entropy import sp800_22, sp800_90b
from ..service import Cosmomine, bundled_data

LIMITS = [
    "Statistical tests can reject a bad generator. They can never show that data is secret or unpredictable.",
    "The estimators assume the attacker sees only the source's statistics. Here the attacker has the published files, so the credited entropy of every astronomical source is 0.",
    "Only 9 of 15 SP 800-22 tests and 5 of 10 SP 800-90B estimators are implemented; neither is NIST's own validated software.",
    "SP 800-90B asks for 1,000,000 raw consecutive samples. The TESS and Gaia sources have far fewer, and TESS cadences with quality flags were removed.",
    "Results for the operating-system and combined sources differ slightly in every run, because fresh random bytes are drawn.",
]


def run(app: Cosmomine, cfg: dict[str, Any]) -> dict[str, Any]:
    e = cfg["entropy"]
    cat = app.catalogue(cfg["catalogue"])
    config = MappingConfig.for_catalogue(cat, cfg["epoch"], selection=Selection(count=len(cat.stars), rank_by="source_id"), quantum_exponent=cfg["quantum_exponent"])
    observations = src.load_observations(bundled_data() / "observations")
    sources = src.all_sources(cat, build_map(cat, config), observations)
    again = src.all_sources(app.catalogue(cfg["catalogue"]), build_map(cat, config), src.load_observations(bundled_data() / "observations"))
    size = max(e["stream_sequences"] * e["sequence_bits"], e["estimator_bits"]) // 8
    rows = []
    for source, twin in zip(sources, again):
        started = time.perf_counter()
        data = source.make(size)
        seconds = time.perf_counter() - started
        recomputed = hashlib.sha256(data).digest() == hashlib.sha256(twin.make(size)).digest()
        bits = sp800_22.to_bits(data)
        length = e["sequence_bits"] if len(bits) >= e["sequence_bits"] else e["short_sequence_bits"]
        sequences = [bits[i : i + length] for i in range(0, len(bits) - length + 1, length)][: e["stream_sequences"]]
        tests = sp800_22.run_all(sequences)
        applicable = [t for t in tests.values() if t["applicable"]]
        counts = np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256) / len(data)
        rows.append({
            "key": source.key, "title": source.title, "kind": source.kind, "credited_min_entropy": source.credited_bits,
            "recomputed_from_public_files": recomputed, "bytes": len(data), "seconds_to_produce": seconds,
            "sp800_22": {"sequences": len(sequences), "sequence_bits": length, "tests": tests,
                         "consistent": sum(t["verdict"] == "consistent" for t in applicable), "applicable": len(applicable)},
            "sp800_90b_per_bit": sp800_90b.estimate(bits[: e["estimator_bits"]]),
            "shannon_per_byte_plugin": float(-(counts[counts > 0] * np.log2(counts[counts > 0])).sum()),
        })  # fmt: skip
    return {
        "sources": rows,
        "tess_noise": [_tess(o) for o in observations],
        "remeasurement": remeasurement(cat, cfg),
        "limits": LIMITS,
        "finding": "No astronomical source tested adds credited entropy, because each one is published and was recomputed exactly. "
        "The hash stream of public data gives results like the operating-system generator while containing no secret at all.",
    }


def _tess(obs: src.Observation) -> dict[str, Any]:
    """Noise in the real measurements, using differences of adjacent cadences to remove slow trends."""
    gap = np.diff(obs.cadence) == 1
    noise = float(np.std(np.diff(obs.flux)[gap]) / math.sqrt(2))
    sigma = float(np.median(obs.error))
    trend = np.array([np.median(obs.flux[max(0, i - 15) : i + 16]) for i in range(len(obs.flux))])
    steps = np.round((obs.flux - trend) / (sigma / 4)).astype(int)
    return {
        "id": obs.meta["id"], "samples": len(obs.flux), "median_error": sigma, "measured_noise": noise,
        "noise_over_error": noise / sigma, "quantum": "median error / 4",
        "marginal_min_entropy_per_sample": sp800_90b.most_common_value(steps),
        "gaussian_theory_per_sample": -math.log2(math.erf(0.125 / math.sqrt(2))),
        "seconds_per_sample": 120,
        "meaning": "Bits an attacker would lack only if the measurement were fresh and never disclosed. For this published file the figure is 0.",
    }  # fmt: skip


def _float(value: Decimal | None) -> float:
    return math.nan if value is None else float(value)


def remeasurement(cat: Catalogue, cfg: dict[str, Any]) -> dict[str, Any]:
    """SIMULATION from the published DR3 covariances: would a second, equally good survey land in the same cells?

    This shows the conflict between the two goals. Noise large enough to be useful as
    entropy is noise large enough to stop two observers from agreeing on the map.
    """
    e = cfg["entropy"]
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(cfg["seed"].encode()).digest()[:8], "big"))
    names = ("ra", "dec", "parallax", "pmra", "pmdec")
    years = float(Decimal(cfg["epoch"]) - Decimal(cat.reference_epoch))
    mas = math.pi / 648000000
    stars = [s for s in cat.stars if all(s[c] is not None for c in CORRELATIONS) and s["pmra"] is not None]
    ra, dec = (np.radians([_float(s[n]) for s in stars]) for n in ("ra", "dec"))
    p = np.stack([-np.sin(ra), np.cos(ra), 0 * ra], 1)
    q = np.stack([-np.sin(dec) * np.cos(ra), -np.sin(dec) * np.sin(ra), np.cos(dec)], 1)
    cov = np.empty((len(stars), 5, 5))
    for n, s in enumerate(stars):
        sig = np.array([_float(s[f"{a}_error"]) for a in names])
        corr = np.eye(5)
        k = 0
        for i in range(5):
            for j in range(i + 1, 5):
                corr[i, j] = corr[j, i] = _float(s[CORRELATIONS[k]])
                k += 1
        cov[n] = corr * np.outer(sig, sig)
    out = []
    for label, t in (("reference epoch", 0.0), (f"epoch {cfg['epoch']}", years)):
        jac = np.array([[1, 0, 0, t, 0], [0, 1, 0, 0, t]], dtype=float)
        c2 = jac @ cov @ jac.T
        chol = np.linalg.cholesky(c2)
        area = np.sqrt(np.linalg.det(c2))
        for exponent in e["remeasure_exponents"]:
            step = 10.0**-exponent
            phase = rng.random((e["remeasure_trials"], len(stars), 3))  # true position within its cell
            z = rng.standard_normal((e["remeasure_trials"], len(stars), 2))
            d = np.einsum("nij,tnj->tni", chol, z) * mas
            move = (d[..., :1] * p + d[..., 1:] * q) / step
            same = (np.floor(phase + move) == 0).all(axis=2).mean(axis=0)
            bright = np.argsort([_float(s["mag"]) for s in stars])[: cfg["count"]]
            chosen = same[bright]
            out.append({
                "at": label, "quantum_exponent": exponent, "cell_mas": step / mas,
                "median_position_error_mas": float(np.median(np.sqrt(np.trace(c2, axis1=1, axis2=2) / 2))),
                "stars_in_same_cell": float(same.mean()),
                "log10_chance_whole_map_agrees": None if (chosen == 0).any() else float(np.log10(chosen).sum()),
                "uncertainty_bits_per_star": float(np.median(np.maximum(0, np.log2(2 * math.pi * math.e * area * mas**2 / step**2)))),
            })  # fmt: skip
    return {"kind": "simulation based on published covariances", "stars": len(stars), "map_stars": cfg["count"], "trials": e["remeasure_trials"], "rows": out,
            "note": "uncertainty_bits is the Gaussian entropy of the measurement error in units of one cell. It is not secret: COSMOMINE and any attacker both use the single published value."}  # fmt: skip
