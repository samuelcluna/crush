"""T4: métricas de distribuição do E1 (AC-2.2, AC-2.3, S-39)."""

import math

import numpy as np
import pytest
import scipy.stats

from crushrepro import metrics


def test_counts_per_osd():
    m = {0: (0, 1, 2), 1: (2, 3, 0), 2: (3,)}
    counts = metrics.counts_per_osd(m, [0, 1, 2, 3, 4])
    assert counts.tolist() == [2, 1, 2, 2, 0]


def test_counts_per_osd_rejects_unknown_osd():
    with pytest.raises(ValueError):
        metrics.counts_per_osd({0: (0, 9)}, [0, 1])


def test_expected_counts_use_weights():
    expected = metrics.expected_counts(np.array([1.0, 2.0, 1.0]), n_entries=1000, replicas=3)
    assert expected.tolist() == pytest.approx([750.0, 1500.0, 750.0])


def test_chi2_matches_hand_computed_value():
    # O = [10, 20, 30], pesos iguais, N = 20, R = 3: E = 20 em cada OSD.
    # χ² = (100 + 0 + 100) / 20 = 10, df = 2, p = exp(-10/2).
    stats = metrics.distribution_stats(np.array([10, 20, 30]), np.ones(3), n_entries=20, replicas=3)
    assert stats.chi2 == pytest.approx(10.0)
    assert stats.df == 2
    assert stats.p_value == pytest.approx(math.exp(-5.0))
    ref = scipy.stats.chisquare([10, 20, 30], [20, 20, 20])
    assert stats.chi2 == pytest.approx(ref.statistic)
    assert stats.p_value == pytest.approx(ref.pvalue)
    assert stats.verdict == "não compatível"


def test_chi2_weighted_matches_scipy():
    observed = np.array([4, 11, 6, 9])
    weights = np.array([1.0, 2.0, 1.0, 2.0])
    stats = metrics.distribution_stats(observed, weights, n_entries=10, replicas=3)
    ref = scipy.stats.chisquare(observed, [5.0, 10.0, 5.0, 10.0])
    assert stats.chi2 == pytest.approx(ref.statistic)
    assert stats.p_value == pytest.approx(ref.pvalue)
    assert stats.verdict == "compatível"


def test_verdict_threshold():
    assert metrics.verdict(0.05) == "compatível"
    assert metrics.verdict(0.0499) == "não compatível"
    assert metrics.verdict(0.9) == "compatível"
    assert metrics.verdict(0.02, alpha=0.01) == "compatível"


def test_var_ratio_cv_maxmean_known_vector():
    # Σ(O−E)² = 200; Σ N R p (1 − p) = 3 × 60 × (1/3)(2/3) = 40 → razão 5.
    # u = [0,5; 1; 1,5]: média 1, desvio (ddof 0) √(1/6), máx/média 1,5.
    stats = metrics.distribution_stats(np.array([10, 20, 30]), np.ones(3), n_entries=20, replicas=3)
    assert stats.var_ratio == pytest.approx(5.0)
    assert stats.cv == pytest.approx(math.sqrt(1 / 6))
    assert stats.max_mean == pytest.approx(1.5)


def test_bad_mappings_counted():
    m = {0: (0, 1, 2), 1: (0, 1), 2: (), 3: (2, 1, 0)}
    assert metrics.bad_mappings(m, replicas=3) == 2
    assert metrics.bad_mappings(m, replicas=2) == 1


def test_by_weight_groups_normalized_utilization():
    # E = [5, 10, 5, 10] → u = [0,8; 1,1; 1,2; 0,9]
    groups = metrics.by_weight(np.array([4, 11, 6, 9]), np.array([1.0, 2.0, 1.0, 2.0]),
                               n_entries=10, replicas=3)
    assert [g.weight for g in groups] == [1.0, 2.0]
    light, heavy = groups
    assert light.n_osds == 2 and heavy.n_osds == 2
    assert (light.mean_u, light.min_u, light.max_u) == pytest.approx((1.0, 0.8, 1.2))
    assert (heavy.mean_u, heavy.min_u, heavy.max_u) == pytest.approx((1.0, 0.9, 1.1))
