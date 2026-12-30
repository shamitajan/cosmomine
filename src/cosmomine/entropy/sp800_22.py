"""Nine of the fifteen NIST SP 800-22 Rev. 1a tests, written from the specification.

Not implemented: non-overlapping and overlapping template matching, Maurer's
universal test, linear complexity, random excursions and its variant. Passing any
of these tests says nothing about entropy: a hash of a public constant passes too.
NIST itself announced in 2022 that the document will be revised to reject its use
for assessing cryptographic random number generators.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from scipy.special import erfc, gammaincc, ndtr

Bits = np.ndarray
ALPHA = 0.01


class NotApplicable(ValueError):
    """The sequence is too short, or a prerequisite of the test is not met."""


def to_bits(data: bytes) -> Bits:
    return np.unpackbits(np.frombuffer(data, dtype=np.uint8))


def _need(bits: Bits, n: int) -> None:
    if len(bits) < n:
        raise NotApplicable(f"needs at least {n} bits")


def frequency(bits: Bits) -> list[float]:
    n = len(bits)
    s = abs(2 * int(bits.sum()) - n)
    return [float(erfc(s / np.sqrt(2 * n)))]


def block_frequency(bits: Bits, m: int = 128) -> list[float]:
    count = len(bits) // m
    if count < 1:
        raise NotApplicable("no complete block")
    pi = bits[: count * m].reshape(count, m).mean(axis=1)
    return [float(gammaincc(count / 2, 4 * m * float(((pi - 0.5) ** 2).sum()) / 2))]


def runs(bits: Bits) -> list[float]:
    n = len(bits)
    pi = float(bits.mean())
    if abs(pi - 0.5) >= 2 / np.sqrt(n):
        return [0.0]  # the specification sets the P-value to 0 when the frequency prerequisite fails
    v = 1 + int(np.count_nonzero(bits[1:] != bits[:-1]))
    return [float(erfc(abs(v - 2 * n * pi * (1 - pi)) / (2 * np.sqrt(2 * n) * pi * (1 - pi))))]


_LONGEST = (
    (750000, 10000, 10, (0.0882, 0.2092, 0.2483, 0.1933, 0.1208, 0.0675, 0.0727)),
    (6272, 128, 4, (0.1174, 0.2430, 0.2493, 0.1752, 0.1027, 0.1124)),
    (128, 8, 1, (0.2148, 0.3672, 0.2305, 0.1875)),
)


def longest_run(bits: Bits) -> list[float]:
    _need(bits, 128)
    _, m, low, probabilities = next(row for row in _LONGEST if len(bits) >= row[0])
    count = len(bits) // m
    blocks = bits[: count * m].reshape(count, m).astype(np.int32)
    run = best = np.zeros(count, dtype=np.int32)
    for column in range(m):
        run = (run + 1) * blocks[:, column]
        best = np.maximum(best, run)
    k = len(probabilities) - 1
    seen = np.bincount(np.clip(best - low, 0, k), minlength=k + 1)
    expected = count * np.array(probabilities)
    return [float(gammaincc(k / 2, float(((seen - expected) ** 2 / expected).sum()) / 2))]


def _gf2_rank(rows: list[int]) -> int:
    rank = 0
    while rows:
        pivot = rows.pop()
        if pivot:
            rank += 1
            low = pivot & -pivot
            rows = [r ^ pivot if r & low else r for r in rows]
    return rank


def matrix_rank(bits: Bits) -> list[float]:
    count = len(bits) // 1024
    if count < 38:
        raise NotApplicable("needs at least 38912 bits")
    words = np.frombuffer(np.packbits(bits[: count * 1024]).tobytes(), dtype=">u4").reshape(count, 32)
    ranks = [_gf2_rank([int(w) for w in matrix]) for matrix in words]
    f0, f1 = ranks.count(32), ranks.count(31)
    observed = np.array([f0, f1, count - f0 - f1])
    expected = count * np.array([0.2888, 0.5776, 0.1336])
    return [float(np.exp(-float(((observed - expected) ** 2 / expected).sum()) / 2))]


def spectral(bits: Bits) -> list[float]:
    n = len(bits)
    _need(bits, 1000)
    size = np.abs(np.fft.rfft(2.0 * bits - 1.0))[: n // 2]
    n0, n1 = 0.95 * n / 2, int(np.count_nonzero(size < np.sqrt(np.log(1 / 0.05) * n)))
    return [float(erfc(abs((n1 - n0) / np.sqrt(n * 0.95 * 0.05 / 4)) / np.sqrt(2)))]


def cumulative_sums(bits: Bits) -> list[float]:
    n = len(bits)
    steps = 2 * bits.astype(np.int64) - 1
    out = []
    for x in (steps, steps[::-1]):
        z = int(np.abs(np.cumsum(x)).max())
        root = np.sqrt(n)
        a = np.arange((-n // z + 1) // 4, (n // z - 1) // 4 + 1)
        b = np.arange((-n // z - 3) // 4, (n // z - 1) // 4 + 1)
        first = (ndtr((4 * a + 1) * z / root) - ndtr((4 * a - 1) * z / root)).sum()
        second = (ndtr((4 * b + 3) * z / root) - ndtr((4 * b + 1) * z / root)).sum()
        out.append(float(np.clip(1 - first + second, 0, 1)))
    return out


def _pattern_counts(bits: Bits, m: int) -> np.ndarray:
    if m == 0:
        return np.array([len(bits)])
    extended = np.concatenate([bits, bits[: m - 1]]).astype(np.int64)
    value = np.zeros(len(bits), dtype=np.int64)
    for i in range(m):
        value = value * 2 + extended[i : i + len(bits)]
    return np.bincount(value, minlength=2**m)


def serial(bits: Bits, m: int | None = None) -> list[float]:
    n = len(bits)
    m = m or max(3, min(16, int(np.log2(n)) - 3))

    def psi(k: int) -> float:
        return 0.0 if k <= 0 else float(2**k / n * (_pattern_counts(bits, k).astype(float) ** 2).sum() - n)

    p0, p1, p2 = psi(m), psi(m - 1), psi(m - 2)
    return [float(gammaincc(2 ** (m - 2), (p0 - p1) / 2)), float(gammaincc(2 ** (m - 3), (p0 - 2 * p1 + p2) / 2))]


def approximate_entropy(bits: Bits, m: int | None = None) -> list[float]:
    n = len(bits)
    m = m or max(2, min(10, int(np.log2(n)) - 6))

    def phi(k: int) -> float:
        c = _pattern_counts(bits, k) / n
        c = c[c > 0]
        return float((c * np.log(c)).sum())

    chi2 = 2 * n * (np.log(2) - (phi(m) - phi(m + 1)))
    return [float(gammaincc(2 ** (m - 1), max(chi2, 0.0) / 2))]


TESTS: dict[str, Callable[[Bits], list[float]]] = {
    "Frequency": frequency,
    "Block frequency": block_frequency,
    "Runs": runs,
    "Longest run of ones": longest_run,
    "Binary matrix rank": matrix_rank,
    "Spectral (DFT)": spectral,
    "Cumulative sums": cumulative_sums,
    "Serial": serial,
    "Approximate entropy": approximate_entropy,
}


def run_all(sequences: list[Bits]) -> dict[str, dict[str, object]]:
    """Run every test on every sequence. A sequence passes a test only if all its P-values are >= 0.01."""
    out: dict[str, dict[str, object]] = {}
    for name, test in TESTS.items():
        try:
            p = [test(s) for s in sequences]
        except NotApplicable as exc:
            out[name] = {"applicable": False, "reason": str(exc)}
            continue
        passed = sum(all(v >= ALPHA for v in row) for row in p)
        k, per_row = len(p), len(p[0])
        entry: dict[str, object] = {"applicable": True, "sequences": k, "passed": passed, "p_values_per_sequence": per_row}
        first = np.array([row[0] for row in p])
        entry["median_p"] = float(np.median(first))
        if k >= 55:  # SP 800-22 section 4.2 asks for at least 55 sequences for these two checks
            each = [sum(row[i] >= ALPHA for row in p) / k for i in range(per_row)]
            floor = 1 - ALPHA - 3 * np.sqrt(ALPHA * (1 - ALPHA) / k)
            hist = np.bincount(np.minimum((first * 10).astype(int), 9), minlength=10)
            uniform = float(gammaincc(4.5, float(((hist - k / 10) ** 2 / (k / 10)).sum()) / 2))
            entry.update(proportion=min(each), proportion_floor=float(floor), uniformity_p=uniform,
                         verdict="consistent" if min(each) >= floor and uniform >= 1e-4 else "not consistent")  # fmt: skip
        else:
            entry["verdict"] = "consistent" if passed == k else "not consistent"
        out[name] = entry
    return out
