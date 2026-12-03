"""T11: métricas de movimentação (AC-3.2, AC-3.3, AC-3.5, S-7)."""

import pytest

from crushrepro import metrics


def test_identical_mappings_move_zero():
    m = {0: (1, 2, 3), 1: (4, 5, 6), 2: (7, 8, 9)}
    mv = metrics.movement(m, dict(m), replicas=3)
    assert mv == metrics.Movement(moved_replicas=0, frac_moved=0.0, remapped_entries=0, frac_remapped=0.0)


def test_moved_replicas_is_set_difference():
    before = {0: (1, 2, 3), 1: (4, 5, 6), 2: (7, 8, 9), 3: (1, 2, 3)}
    after = {0: (3, 2, 1), 1: (4, 5, 0), 2: (0, 10, 9), 3: (1, 2)}
    mv = metrics.movement(before, after, replicas=3)
    # x=0: só ordem (0); x=1: 6 saiu (1); x=2: 7 e 8 saíram (2); x=3: 3 sumiu (1)
    assert mv.moved_replicas == 4
    assert mv.frac_moved == pytest.approx(4 / 12)


def test_remapped_entries_counts_changed_sets():
    before = {0: (1, 2, 3), 1: (4, 5, 6), 2: (7, 8, 9), 3: (1, 2, 3)}
    after = {0: (3, 2, 1), 1: (4, 5, 0), 2: (7, 8, 9), 3: (1, 2)}
    mv = metrics.movement(before, after, replicas=3)
    assert mv.remapped_entries == 2
    assert mv.frac_remapped == pytest.approx(0.5)


def test_movement_rejects_different_x_sets():
    with pytest.raises(ValueError):
        metrics.movement({0: (1,), 1: (2,)}, {0: (1,)}, replicas=1)


def test_m_optimal_uses_larger_total_weight():
    base = {i: 1.0 for i in range(10)}
    added = {**base, 10: 1.0, 11: 1.0}
    assert metrics.m_optimal(base, added) == pytest.approx(2 / 12)        # adição: Δw / W'
    removed = {i: 1.0 for i in range(8)}
    assert metrics.m_optimal(base, removed) == pytest.approx(2 / 10)      # remoção: Δw / W
    reweighted = {**base, 0: 1.5}
    assert metrics.m_optimal(base, reweighted) == pytest.approx(0.5 / 10.5)
    assert metrics.m_optimal(reweighted, base) == pytest.approx(0.5 / 10.5)


def test_doubling_requires_half():
    base = {i: 1.0 for i in range(7290)}
    doubled = {i: 1.0 for i in range(14580)}
    assert metrics.m_optimal(base, doubled) == pytest.approx(0.5)


def test_tv_equals_m_optimal_for_pure_add_and_remove():
    base = {i: w for i, w in enumerate([1.0, 2.0, 1.0, 2.0, 3.0])}
    added = {**base, 5: 2.0, 6: 1.0}
    removed = {i: w for i, w in base.items() if i not in (1, 4)}
    assert metrics.tv_optimal(base, added) == pytest.approx(metrics.m_optimal(base, added))
    assert metrics.tv_optimal(base, removed) == pytest.approx(metrics.m_optimal(base, removed))


def test_tv_reweight_known_value():
    # bucket de 16 itens do E2c (1,0 nos pares, 2,0 nos ímpares), osd.0 × 1,5
    before = {i: 1.0 if i % 2 == 0 else 2.0 for i in range(16)}
    after = {**before, 0: 1.5}
    assert metrics.tv_optimal(before, after) == pytest.approx(0.0195578231, abs=1e-9)


def test_movement_factor_is_ratio():
    mv = metrics.Movement(moved_replicas=30, frac_moved=0.1, remapped_entries=25, frac_remapped=0.25)
    assert metrics.movement_factor(mv, 0.05) == pytest.approx(2.0)
    assert metrics.movement_factor(mv, 0.1) == pytest.approx(1.0)
