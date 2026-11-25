"""T10: mutações com a semântica do builder do Ceph (AC-3.2, AC-4.1, S-24, S-40)."""

import pytest

from crushrepro import mapgen

SEED = 20061111


def _by_name(m):
    return {b.name: b for b in m.buckets}


def _item(bucket, name):
    [item] = [i for i in bucket.items if i.name == name]
    return item


def _shelves_in(bucket):
    return [i for i in bucket.items]


def test_add_shelves_round_robin_interleaves_rows():
    base = mapgen.fig5_base("straw2")
    m = mapgen.add_shelves(base, 12)
    buckets = _by_name(m)
    assert len(m.devices) == 7290 + 120
    for j in range(12):
        cab = buckets[f"cab{j % 9}-{(j // 9) % 9}"]
        added = [i for i in cab.items if i.name.startswith("added")]
        assert len(added) == 1 and added[0] is cab.items[-1] and added[0].weight == 10.0
        shelf = buckets[added[0].name]
        assert shelf.alg == "straw2" and shelf.type_name == "shelf"
        assert [i.name for i in shelf.items] == [f"osd.{d}" for d in range(7290 + 10 * j, 7300 + 10 * j)]
    assert _item(buckets["row0"], "cab0-0").weight == 100.0
    assert _item(buckets["root"], "row0").weight == 830.0     # cab0-0 e cab0-1
    assert sum(i.weight for i in buckets["root"].items) == 7410.0
    # o mapa original não muda
    assert len(base.devices) == 7290 and len(_by_name(base)["cab0-0"].items) == 9


def test_add_shelves_continues_round_robin_on_added_map():
    once = mapgen.add_shelves(mapgen.fig5_base("list"), 10)
    twice = mapgen.add_shelves(mapgen.add_shelves(mapgen.fig5_base("list"), 4), 6)
    assert mapgen.render(once) == mapgen.render(twice)


def test_new_bucket_ids_continue_sequence():
    base = mapgen.fig5_base("straw")
    m = mapgen.add_shelves(base, 2)
    assert sorted(b.id for b in m.buckets)[:2] == [min(b.id for b in base.buckets) - 2,
                                                  min(b.id for b in base.buckets) - 1]
    names = [b.name for b in m.buckets]
    # filhos definidos antes dos pais
    assert names.index("added0") < names.index("cab0-0") and names.index("added1") < names.index("cab1-0")


def test_remove_shelves_seeded_is_deterministic():
    base = mapgen.fig5_base("straw2")
    a = mapgen.remove_shelves(base, 30, SEED)
    b = mapgen.remove_shelves(base, 30, SEED)
    c = mapgen.remove_shelves(base, 30, SEED + 1)
    assert mapgen.render(a) == mapgen.render(b)
    assert mapgen.render(a) != mapgen.render(c)
    removed = {b.name for b in base.buckets} - {b.name for b in a.buckets}
    assert len(removed) == 30 and all(n.startswith("shelf") for n in removed)
    # j-ésima remoção sai do cabinet j do rodízio
    for j in range(30):
        r, c_ = j % 9, (j // 9) % 9
        assert sum(n.startswith(f"shelf{r}-{c_}-") for n in removed) == 1
    assert len(a.devices) == 7290 - 300
    assert sum(mapgen.device_weights(a).values()) == 6990.0
    # remoções menores são prefixo das maiores (mesmo seed)
    small = {b.name for b in base.buckets} - {b.name for b in mapgen.remove_shelves(base, 9, SEED).buckets}
    assert small <= removed


def test_tree_removal_sets_weight_zero_and_keeps_pos():
    base = mapgen.fig5_base("tree")
    m = mapgen.remove_shelves(base, 1, SEED)
    cab = _by_name(m)["cab0-0"]
    assert len(cab.items) == 9
    zero = [(p, i) for p, i in enumerate(cab.items) if i.weight == 0.0]
    assert len(zero) == 1
    assert [i.pos for i in cab.items] == list(range(9))
    assert len(m.devices) == 7290
    weights = mapgen.device_weights(m)
    assert len(weights) == 7280
    removed_shelf = _by_name(m)[zero[0][1].name]
    assert all(int(i.name.split(".")[1]) not in weights for i in removed_shelf.items)
    assert _item(_by_name(m)["root"], "row0").weight == 800.0
    assert f"item {zero[0][1].name} weight 0.00000 pos {zero[0][0]}" in mapgen.render(m)


def test_tree_remove_item_head_keeps_pos():
    m = mapgen.remove_item(mapgen.flat_map("tree", [1.0] * 8), "root", "head")
    root = _by_name(m)["root"]
    assert [(i.name, i.weight, i.pos) for i in root.items][-1] == ("osd.7", 0.0, 7)
    assert [i.pos for i in root.items] == list(range(8))
    assert sorted(mapgen.device_weights(m)) == list(range(7))


def test_list_add_appends_at_head():
    m = mapgen.add_item(mapgen.flat_map("list", [1.0] * 4), "root", 1.0)
    root = _by_name(m)["root"]
    assert [i.name for i in root.items] == ["osd.0", "osd.1", "osd.2", "osd.3", "osd.4"]
    assert m.devices[4] == 1.0
    text = mapgen.render(m).splitlines()
    assert text.index("\titem osd.4 weight 1.00000") > text.index("\titem osd.3 weight 1.00000")
    cab = _by_name(mapgen.add_shelves(mapgen.fig5_base("list"), 1))["cab0-0"]
    assert cab.items[-1].name == "added0"


def test_tree_add_item_gets_next_pos():
    m = mapgen.add_item(mapgen.flat_map("tree", [1.0] * 4), "root", 1.0)
    assert [i.pos for i in _by_name(m)["root"].items] == [0, 1, 2, 3, 4]


def test_add_item_respects_tree_limit():
    with pytest.raises(ValueError, match="64"):
        mapgen.render(mapgen.add_item(mapgen.flat_map("tree", [1.0] * 64), "root", 1.0))


def test_list_tail_removal_removes_first_item():
    m = mapgen.remove_item(mapgen.flat_map("list", [1.0] * 4), "root", "tail")
    assert [i.name for i in _by_name(m)["root"].items] == ["osd.1", "osd.2", "osd.3"]
    assert 0 not in m.devices
    head = mapgen.remove_item(mapgen.flat_map("list", [1.0] * 4), "root", "head")
    assert [i.name for i in _by_name(head)["root"].items] == ["osd.0", "osd.1", "osd.2"]


def test_reweight_updates_ancestor_weights():
    m = mapgen.reweight(mapgen.fig5_base("straw2"), 0, 1.5)
    b = _by_name(m)
    assert _item(b["shelf0-0-0"], "osd.0").weight == 1.5
    assert _item(b["cab0-0"], "shelf0-0-0").weight == 10.5
    assert _item(b["row0"], "cab0-0").weight == 90.5
    assert _item(b["root"], "row0").weight == 810.5
    assert mapgen.device_weights(m)[0] == 1.5 and m.devices[0] == 1.5
    flat = mapgen.reweight(mapgen.flat_map("straw", [1.0, 2.0] * 8), 0, 0.5)
    assert _item(_by_name(flat)["root"], "osd.0").weight == 0.5


def test_doubled_cluster_has_14580_devices():
    for alg in ("tree", "list", "straw", "straw2"):
        m = mapgen.add_shelves(mapgen.fig5_base(alg), 729)
        assert len(m.devices) == 14580
        assert {len(b.items) for b in m.buckets if b.type_name == "cabinet"} == {18}
        mapgen.render(m)   # dentro do limite do tree


def test_doubled_removal_of_originals_leaves_only_added():
    doubled = mapgen.add_shelves(mapgen.fig5_base("list"), 729)
    m = mapgen.remove_shelves(doubled, 729, SEED, originals_only=True)
    cabs = [b for b in m.buckets if b.type_name == "cabinet"]
    assert all(i.name.startswith("added") for b in cabs for i in b.items)
    assert sorted(mapgen.device_weights(m)) == list(range(7290, 14580))
    tree = mapgen.remove_shelves(mapgen.add_shelves(mapgen.fig5_base("tree"), 729), 729, SEED, originals_only=True)
    assert sorted(mapgen.device_weights(tree)) == list(range(7290, 14580))


def test_rush_t_add_round_robin_over_27_subtrees():
    m = mapgen.add_shelves(mapgen.rush_t_emulation(27, 27, 10, "shelf"), 729)
    b = _by_name(m)
    assert {len(b[f"subtree{g}"].items) for g in range(27)} == {54}
    for j in (0, 1, 26, 27, 728):
        sub = b[f"subtree{j % 27}"]
        assert f"added{j}" in [i.name for i in sub.items]
    assert b["subtree0"].items[27].name == "added0" and b["subtree0"].items[27].pos == 27
    assert b["added0"].alg == "uniform" and len(b["added0"].items) == 10


def test_rush_t_removal_seeded_round_robin_weight_zero():
    base = mapgen.rush_t_emulation(27, 27, 10, "shelf")
    m = mapgen.remove_shelves(base, 30, SEED)
    assert mapgen.render(m) == mapgen.render(mapgen.remove_shelves(base, 30, SEED))
    b = _by_name(m)
    zeros = {g: [i for i in b[f"subtree{g}"].items if i.weight == 0.0] for g in range(27)}
    assert [len(zeros[g]) for g in range(27)] == [2, 2, 2] + [1] * 24
    assert all(len(b[f"subtree{g}"].items) == 27 for g in range(27))
    assert len(mapgen.device_weights(m)) == 7290 - 300


def test_rush_p_add_at_end_and_seeded_removal():
    base = mapgen.rush_p_emulation(729, 10, "shelf")
    added = mapgen.add_shelves(base, 3)
    assert [i.name for i in _by_name(added)["root"].items][-3:] == ["added0", "added1", "added2"]
    m9 = mapgen.remove_shelves(base, 9, SEED)
    m27 = mapgen.remove_shelves(base, 27, SEED)
    gone = lambda m: {b.name for b in base.buckets} - {b.name for b in m.buckets}  # noqa: E731
    assert len(gone(m9)) == 9 and gone(m9) <= gone(m27)
    assert mapgen.render(m9) == mapgen.render(mapgen.remove_shelves(base, 9, SEED))
