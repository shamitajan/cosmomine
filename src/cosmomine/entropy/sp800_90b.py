"""Five of the ten non-IID min-entropy estimators of NIST SP 800-90B, section 6.3, for bit strings.

Implemented: most common value, collision, Markov, t-tuple, longest repeated
substring. Not implemented: compression and the four predictors, so the reported
minimum can only be equal to or higher than the full suite's. This is not NIST's
validated tool. SP 800-90B also asks for 1,000,000 consecutive raw samples and a
justified model of the physical source.

What such an estimator can never see: whether the attacker already has the data.
"""

from __future__ import annotations

import numpy as np

Z = 2.5758293035489008
MAX_TUPLE = 128


def _upper(p: float, n: int) -> float:
    return min(1.0, p + Z * float(np.sqrt(p * (1 - p) / (n - 1))))


def _bits(p: float) -> float:
    return max(0.0, -float(np.log2(p)))


def most_common_value(symbols: np.ndarray) -> float:
    n = len(symbols)
    return _bits(_upper(float(np.unique(symbols, return_counts=True)[1].max()) / n, n))


def collision(bits: np.ndarray) -> float:
    """6.3.2 for binary input, where the expected collision time reduces to 2 + 2p(1-p)."""
    times, i, values = [], 0, bits.tolist()
    n = len(values)
    while i + 1 < n:
        if values[i] == values[i + 1]:
            step = 2
        elif i + 2 < n:
            step = 3
        else:
            break
        times.append(step)
        i += step
    t = np.array(times, dtype=float)
    lower = float(t.mean() - Z * t.std(ddof=1) / np.sqrt(len(t)))
    inside = 1.25 - 0.5 * max(lower, 2.0)
    return _bits(0.5 + float(np.sqrt(inside)) if inside > 0 else 0.5)


def markov(bits: np.ndarray) -> float:
    """6.3.3: probability of the likeliest 128-bit path under a first-order model."""
    b = bits.astype(np.int64)
    p1 = float(b.mean())
    c = np.bincount(b[:-1] * 2 + b[1:], minlength=4).reshape(2, 2).astype(float)
    t = c / np.maximum(c.sum(axis=1, keepdims=True), 1)
    with np.errstate(divide="ignore"):
        l0, l1 = np.log2(1 - p1), np.log2(p1)
        lt = np.log2(t)
    (l00, l01), (l10, l11) = lt

    def path(*terms: tuple[float, int]) -> float:
        return float(sum(k * v for v, k in terms if k))

    best = max(
        path((l0, 1), (l00, 127)),
        path((l0, 1), (l01, 64), (l10, 63)),
        path((l0, 1), (l01, 1), (l11, 126)),
        path((l1, 1), (l10, 1), (l00, 126)),
        path((l1, 1), (l10, 64), (l01, 63)),
        path((l1, 1), (l11, 127)),
    )
    return min(max(0.0, -best / 128), 1.0)


def tuples(bits: np.ndarray) -> tuple[float, float, bool]:
    """6.3.5 and 6.3.6 together: (t-tuple, longest repeated substring, was the length capped)."""
    n = len(bits)
    ids = bits.astype(np.int64)
    t_best = lrs_best = 0.0
    width, capped = 1, False
    while True:
        counts = np.unique(ids, return_counts=True)[1]
        top = int(counts.max())
        if top < 2:
            break
        windows = n - width + 1
        if top >= 35:
            t_best = max(t_best, (top / windows) ** (1 / width))
        else:
            c = counts.astype(float)
            pairs = float((c * (c - 1)).sum()) / (windows * (windows - 1.0))
            lrs_best = max(lrs_best, pairs ** (1 / width))
        if width >= MAX_TUPLE:
            capped = True
            break
        ids = np.unique(ids, return_inverse=True)[1][:-1] * 2 + bits[width:]
        width += 1
    t = _bits(_upper(t_best, n)) if t_best else 1.0
    lrs = _bits(_upper(lrs_best, n)) if lrs_best else 1.0
    return t, lrs, capped


def estimate(bits: np.ndarray) -> dict[str, float | int | bool]:
    """Per-bit estimates in bits of min-entropy, 0 to 1. Upper bounds on a source model, not guarantees."""
    t, lrs, capped = tuples(bits)
    out: dict[str, float | int | bool] = {
        "most_common_value": most_common_value(bits),
        "collision": collision(bits),
        "markov": markov(bits),
        "t_tuple": t,
        "longest_repeated_substring": lrs,
    }
    out["minimum"] = min(float(v) for v in out.values())
    out["tuple_length_capped"] = capped
    out["bits_tested"] = len(bits)
    return out
