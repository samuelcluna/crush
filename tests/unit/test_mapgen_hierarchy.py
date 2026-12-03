"""T9: hierarquias da Fig. 5, emulações de RUSH e hierarquias do E3a (AC-3.1, AC-1.1, S-40, S-42)."""

from collections import Counter

import pytest

from crushrepro import config, e1, e2a, e2b, mapgen

CRUSH_ALGS = ["tree", "list", "straw", "straw2"]
E3A_RUSH_T_SHAPES = {2: (2, 4), 3: (8, 8), 4: (16, 32), 5: (64, 64)}


def _by_name(m):
    return {b.name: b for b in m.buckets}


def _types(m):
    return Counter(b.type_name for b in m.buckets)


def test_fig5_base_has_9x9x9x10():
    m = mapgen.fig5_base("straw2")
    assert m.types == ["osd", "shelf", "cabinet", "row", "root"]
    assert _types(m) == {"root": 1, "row": 9, "cabinet": 81, "shelf": 729}
    assert sorted(m.devices) == list(range(7290))
    assert set(m.devices.values()) == {1.0}
    buckets = _by_name(m)
    assert [i.name for i in buckets["root"].items] == [f"row{r}" for r in range(9)]
    assert [i.name for i in buckets["row4"].items] == [f"cab4-{c}" for c in range(9)]
    assert [i.name for i in buckets["cab4-7"].items] == [f"shelf4-7-{s}" for s in range(9)]
    for r, c, s in [(0, 0, 0), (4, 7, 2), (8, 8, 8)]:
        first = ((r * 9 + c) * 9 + s) * 10
        assert [i.name for i in buckets[f"shelf{r}-{c}-{s}"].items] == [f"osd.{first + d}" for d in range(10)]
    assert {i.weight for i in buckets["cab4-7"].items} == {10.0}
    assert {i.weight for i in buckets["row4"].items} == {90.0}
    assert {i.weight for i in buckets["root"].items} == {810.0}
    ids = [b.id for b in m.buckets]
    assert sorted(ids, reverse=True) == list(range(-1, -len(ids) - 1, -1))


@pytest.mark.parametrize("alg", CRUSH_ALGS)
def test_fig5_all_buckets_use_tested_alg(alg):
    m = mapgen.fig5_base(alg)
    assert {b.alg for b in m.buckets} == {alg}
    assert m.tunables["straw_calc_version"] == 1
    assert mapgen.fig5_base(alg, straw_calc_version=0).tunables["straw_calc_version"] == 0


def test_rush_p_emulation_729_uniform_leaves_of_10():
    m = mapgen.rush_p_emulation(729, 10, "shelf")
    assert m.types == ["osd", "shelf", "root"]
    assert _types(m) == {"root": 1, "shelf": 729}
    root = _by_name(m)["root"]
    assert root.alg == "list" and len(root.items) == 729
    assert {b.alg for b in m.buckets if b.type_name == "shelf"} == {"uniform"}
    assert {len(b.items) for b in m.buckets if b.type_name == "shelf"} == {10}
    assert len(m.devices) == 7290


def test_rush_t_emulation_27x27_two_levels():
    m = mapgen.rush_t_emulation(27, 27, 10, "shelf")
    assert m.types == ["osd", "shelf", "subtree", "root"]
    assert _types(m) == {"root": 1, "subtree": 27, "shelf": 729}
    buckets = _by_name(m)
    assert buckets["root"].alg == "tree"
    assert [i.name for i in buckets["root"].items] == [f"subtree{g}" for g in range(27)]
    subtrees = [b for b in m.buckets if b.type_name == "subtree"]
    assert {b.alg for b in subtrees} == {"tree"} and {len(b.items) for b in subtrees} == {27}
    shelves = [b for b in m.buckets if b.type_name == "shelf"]
    assert {b.alg for b in shelves} == {"uniform"} and {len(b.items) for b in shelves} == {10}
    assert len(m.devices) == 7290


@pytest.mark.parametrize("depth", sorted(E3A_RUSH_T_SHAPES))
def test_e3a_rush_t_shapes(depth):
    groups, per_group = E3A_RUSH_T_SHAPES[depth]
    m = mapgen.rush_t_emulation(groups, per_group, 8, "leaf")
    assert m.types == ["osd", "leaf", "subtree", "root"]
    assert len(m.devices) == 8**depth == groups * per_group * 8
    assert {b.alg for b in m.buckets if b.type_name == "leaf"} == {"uniform"}


@pytest.mark.parametrize("depth", [2, 3, 4, 5])
def test_e3a_hierarchy_has_8_pow_d_devices(depth):
    for alg in CRUSH_ALGS:
        m = mapgen.e3a_hierarchy(alg, depth)
        assert len(m.devices) == 8**depth
        assert m.types == ["osd", "leaf"] + [f"level{l}" for l in range(2, depth)] + ["root"]
        leaves = [b for b in m.buckets if b.type_name == "leaf"]
        assert len(leaves) == 8 ** (depth - 1)
        assert {b.alg for b in leaves} == {"uniform"}
        inner = [b for b in m.buckets if b.type_name != "leaf"]
        assert {b.alg for b in inner} == {alg} and {len(b.items) for b in inner} == {8}


def test_hierarchy_rule_is_chooseleaf_leaf_type():
    assert mapgen.fig5_base("tree").rule == mapgen.Rule("root", "chooseleaf", "shelf")
    assert mapgen.rush_p_emulation(729, 10, "shelf").rule == mapgen.Rule("root", "chooseleaf", "shelf")
    assert mapgen.rush_t_emulation(27, 27, 10, "shelf").rule == mapgen.Rule("root", "chooseleaf", "shelf")
    assert mapgen.e3a_hierarchy("list", 3).rule == mapgen.Rule("root", "chooseleaf", "leaf")
    assert mapgen.rush_p_emulation(64, 8, "leaf").rule == mapgen.Rule("root", "chooseleaf", "leaf")


def _experiment_maps():
    """Mapas-base dos planos de E1 a E3 conhecidos até a T9."""
    for s in e1.expand_scenarios(config.load_params(config.REPO_ROOT / "params" / "e1.yaml")):
        yield s.scenario_id, mapgen.flat_map(s.alg, s.weights)
    for alg in CRUSH_ALGS:
        yield f"e2a-{alg}", mapgen.fig5_base(alg)
        yield f"e2c-{alg}-v0", mapgen.fig5_base(alg, straw_calc_version=0)
        for depth in (2, 3, 4, 5):
            yield f"e3a-{alg}-d{depth}", mapgen.e3a_hierarchy(alg, depth)
    yield "e2a-rush_p", mapgen.rush_p_emulation(729, 10, "shelf")
    yield "e2a-rush_t", mapgen.rush_t_emulation(27, 27, 10, "shelf")
    yield "e2a-rush_t-doubled-shape", mapgen.rush_t_emulation(27, 54, 10, "shelf")
    for depth, (groups, per_group) in E3A_RUSH_T_SHAPES.items():
        yield f"e3a-rush_t-d{depth}", mapgen.rush_t_emulation(groups, per_group, 8, "leaf")
        yield f"e3a-rush_p-d{depth}", mapgen.rush_p_emulation(8 ** (depth - 1), 8, "leaf")
    for alg in ("uniform", "list", "tree", "straw", "straw2"):
        for n in range(4, 65, 4):
            yield f"e2b-{alg}-{n}", mapgen.flat_map(alg, [1.0] * n)
            if not (alg == "tree" and n == 64):
                yield f"e2b-{alg}-{n}-add", mapgen.flat_map(alg, [1.0] * (n + 1))
        for n in range(4, 41, 4):
            yield f"e3b-{alg}-{n}", mapgen.flat_map(alg, [1.0] * n)
    yield "e2c-flat", mapgen.flat_map("straw", [1.0, 2.0] * 8)
    # mapas alterados do plano do E2a, nas séries com bucket tree
    seed = config.load_common()["seed"]
    for point in e2a.plan(config.load_params(config.REPO_ROOT / "params" / "e2a.yaml")):
        if point.alg == "tree":
            base = e2a.base_map(point.config)
            if point.base == "doubled":
                base = e2a.doubled_map(base)
            yield f"e2a-{point.series}-{point.k}", e2a.changed_map(base, point.op, point.k, seed)
    # mapas alterados do plano do E2b
    for point in e2b.plan(config.load_params(config.REPO_ROOT / "params" / "e2b.yaml")):
        base = mapgen.flat_map(point.alg, [1.0] * point.size)
        yield f"e2b-{point.series}-{point.size}", e2b.changed_map(point.series, base)


def test_no_tree_bucket_over_64_items_in_any_experiment_map():
    over = [(name, b.name, len(b.items)) for name, m in _experiment_maps() for b in m.buckets
            if b.alg == "tree" and len(b.items) > mapgen.TREE_MAX_ITEMS]
    assert over == []
