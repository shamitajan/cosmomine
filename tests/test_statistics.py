"""Statistical tests against the worked examples in NIST SP 800-22 Rev. 1a, and estimators against known sources."""

import math

import numpy as np
import pytest

from cosmomine.entropy import sources, sp800_22, sp800_90b
from cosmomine.service import bundled_data


def bits(text):
    return np.array([int(c) for c in text], dtype=np.uint8)


# First 100 binary digits of pi, used throughout section 2 of the publication.
PI100 = bits("1100100100001111110110101010001000100001011010001100001000110100110001001100011001100010100010111000")
RUN128 = bits("11001100000101010110110001001100111000000000001001001101010100010001001111010110100000001101011111001100111001101101100010110010")


@pytest.mark.parametrize(
    ("result", "published"),
    [
        (lambda: sp800_22.frequency(PI100), [0.109599]),
        (lambda: sp800_22.block_frequency(PI100, 10), [0.706438]),
        (lambda: sp800_22.runs(PI100), [0.500798]),
        (lambda: sp800_22.longest_run(RUN128), [0.180598]),
        (lambda: sp800_22.cumulative_sums(PI100), [0.219194, 0.114866]),
        (lambda: sp800_22.serial(bits("0011011101"), 3), [0.808792, 0.670320]),
        (lambda: sp800_22.approximate_entropy(PI100, 2), [0.235301]),
        (lambda: sp800_22.approximate_entropy(bits("0100110101"), 3), [0.261961]),
    ],
)
def test_published_examples(result, published):
    assert result() == pytest.approx(published, abs=1e-5)


def test_good_and_bad_sequences():
    rng = np.random.default_rng(5)
    good = sp800_22.run_all([rng.integers(0, 2, 50000, dtype=np.uint8) for _ in range(60)])
    assert all(t["verdict"] == "consistent" for t in good.values())
    biased = sp800_22.run_all([(rng.random(50000) < 0.53).astype(np.uint8) for _ in range(5)])
    assert biased["Frequency"]["verdict"] == "not consistent"
    assert sp800_22.run_all([bits("01" * 10)])["Binary matrix rank"]["applicable"] is False


def test_matrix_rank_of_known_matrices():
    assert sp800_22._gf2_rank([1 << i for i in range(32)]) == 32
    assert sp800_22._gf2_rank([3, 3, 1, 0]) == 2


@pytest.mark.parametrize("p", [0.5, 0.7, 0.9])
def test_estimators_on_independent_bits(p):
    data = (np.random.default_rng(3).random(300000) < p).astype(np.uint8)
    e = sp800_90b.estimate(data)
    truth = -math.log2(p)
    assert truth * 0.8 < e["minimum"] <= truth + 0.02


def test_estimators_on_dependent_and_repeating_bits():
    rng = np.random.default_rng(4)
    flips = rng.random(200000) < 0.1
    sticky = (np.cumsum(flips) % 2).astype(np.uint8)
    assert sp800_90b.markov(sticky) == pytest.approx(-math.log2(0.9), abs=0.01)
    assert sp800_90b.most_common_value(sticky) > 0.9  # one estimator alone would be badly wrong
    period = np.tile(rng.integers(0, 2, 1000, dtype=np.uint8), 40)
    assert sp800_90b.estimate(period)["minimum"] < 0.1


def test_public_hash_stream_is_recomputable():
    assert sources.hash_stream(b"public", 1000) == sources.hash_stream(b"public", 1000)


def test_observations_are_real_and_intact(tmp_path):
    for o in sources.load_observations(bundled_data() / "observations"):
        assert o.meta["kind"] == "real"
        assert o.meta["licence"]
        assert len(o.flux) == o.meta["rows_kept"] > 18000
