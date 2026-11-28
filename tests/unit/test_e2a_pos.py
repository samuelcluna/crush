"""T37: sub-experimento de sensibilidade à posição do E2a (S-64, S-67; Q1 e Q2 do review parcial)."""

import pytest

from crushrepro import config, e2a_pos, mapgen
from crushrepro.movement import optimal

PARAMS = config.REPO_ROOT / "params" / "e2a_pos.yaml"


def test_plan_has_q1_tail_removal_and_q2_positions():
    plan = e2a_pos.plan(config.load_params(PARAMS))
    assert [(p.series, p.position, p.k) for p in plan] == [
        ("rush_p-remove", "tail", 10), ("rush_p-remove", "tail", 30), ("rush_p-remove", "tail", 90),
        ("crush-list-add", "cab0-0", 10), ("crush-list-add", "cab4-4", 10), ("crush-list-add", "cab8-8", 10),
        ("crush-tree-add", "cab0-0", 10), ("crush-tree-add", "cab4-4", 10), ("crush-tree-add", "cab8-8", 10)]
    assert {p.series: p.alg for p in plan} == {"rush_p-remove": "list", "crush-list-add": "list",
                                               "crush-tree-add": "tree"}


def test_tail_removal_removes_oldest_root_items():
    base = mapgen.rush_p_emulation(729, 10, "shelf")
    root = next(b for b in base.buckets if b.name == "root")
    oldest = [i.name for i in root.items[:3]]
    changed = e2a_pos.changed_map(base, e2a_pos.Point("rush_p-remove", "tail", 30))
    new_root = next(b for b in changed.buckets if b.name == "root")
    assert [i.name for i in new_root.items] == [i.name for i in root.items[3:]]
    assert not set(oldest) & {b.name for b in changed.buckets}
    assert len(mapgen.device_weights(changed)) == 7290 - 30


@pytest.mark.parametrize("alg", ["list", "tree"])
def test_add_shelf_at_fixed_cabinet(alg):
    base = mapgen.fig5_base(alg)
    changed = e2a_pos.changed_map(base, e2a_pos.Point(f"crush-{alg}-add", "cab4-4", 10))
    cab = next(b for b in changed.buckets if b.name == "cab4-4")
    assert cab.items[-1].name == "added0" and cab.items[-1].weight == 10.0
    shelf = next(b for b in changed.buckets if b.name == "added0")
    assert shelf.alg == alg and [i.name for i in shelf.items] == [f"osd.{d}" for d in range(7290, 7300)]
    assert shelf.id == min(b.id for b in base.buckets) - 1
    # nenhum outro cabinet muda
    others = {b.name: b.items for b in changed.buckets if b.type_name == "cabinet" and b.name != "cab4-4"}
    assert others == {b.name: b.items for b in base.buckets if b.type_name == "cabinet" and b.name != "cab4-4"}


def test_add_shelves_to_equals_round_robin_for_first_cabinet():
    """Com uma shelf, o rodízio da S-24 cai em cab0-0: os dois caminhos dão o mesmo mapa."""
    base = mapgen.fig5_base("list")
    assert mapgen.render(mapgen.add_shelves_to(base, "cab0-0", 1)) == mapgen.render(mapgen.add_shelves(base, 1))


def test_optimal_matches_k_over_w():
    base = mapgen.rush_p_emulation(729, 10, "shelf")
    for k in (10, 30, 90):
        changed = e2a_pos.changed_map(base, e2a_pos.Point("rush_p-remove", "tail", k))
        assert optimal(mapgen.device_weights(base), mapgen.device_weights(changed)) == pytest.approx((k / 7290,) * 2)
    fig5 = mapgen.fig5_base("tree")
    changed = e2a_pos.changed_map(fig5, e2a_pos.Point("crush-tree-add", "cab8-8", 10))
    assert optimal(mapgen.device_weights(fig5), mapgen.device_weights(changed)) == pytest.approx((10 / 7300,) * 2)


def test_plan_rejects_unknown_position():
    with pytest.raises(ValueError):
        e2a_pos.plan({"q1": {"k": [10]}, "q2": {"algs": ["list"], "positions": ["cab9-9"], "k": 10}})


def test_tail_removal_uses_public_mapgen_api():
    """R2-7: e2a_pos não depende de função privada do mapgen."""
    assert "mapgen._" not in (config.REPO_ROOT / "src" / "crushrepro" / "e2a_pos.py").read_text()
    base = mapgen.rush_p_emulation(n_leaves=3, leaf_size=2, leaf_type="shelf")
    assert mapgen.render(mapgen.remove_at(base, "root", 0)) == mapgen.render(mapgen._remove_at(base, "root", 0))


@pytest.mark.parametrize("k", [15, 0, 7300])
def test_plan_rejects_k_out_of_range_or_not_multiple(k):
    with pytest.raises(ValueError, match=r"múltiplo de 10 entre 10 e 7290"):
        e2a_pos.plan({"q1": {"k": [k]}, "q2": {"algs": ["list"], "positions": ["cab0-0"], "k": 10}})
