"""T3: modelo e render do gerador de mapas (AC-1.1, AC-1.2)."""

import re

import pytest

from crushrepro import mapgen

JEWEL_LINES = [
    "tunable choose_local_tries 0",
    "tunable choose_local_fallback_tries 0",
    "tunable choose_total_tries 50",
    "tunable chooseleaf_descend_once 1",
    "tunable chooseleaf_vary_r 1",
    "tunable chooseleaf_stable 1",
    "tunable straw_calc_version 1",
    "tunable allowed_bucket_algs 54",
]


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def test_render_starts_with_jewel_tunables():
    text = mapgen.render(mapgen.flat_map("straw2", [1.0] * 4))
    assert _lines(text)[:8] == JEWEL_LINES


def test_render_flat_bucket_items_in_order():
    text = mapgen.render(mapgen.flat_map("list", [1.0, 2.0, 1.0, 2.0, 1.0]))
    lines = _lines(text)
    assert [l for l in lines if l.startswith("device ")] == [f"device {i} osd.{i}" for i in range(5)]
    assert [l for l in lines if re.match(r"type \d+ ", l)] == ["type 0 osd", "type 1 root"]
    start = lines.index("root root {")
    end = lines.index("}", start)
    body = lines[start + 1 : end]
    assert body[:3] == ["id -1", "alg list", "hash 0"]
    assert body[3:] == [
        "item osd.0 weight 1.00000",
        "item osd.1 weight 2.00000",
        "item osd.2 weight 1.00000",
        "item osd.3 weight 2.00000",
        "item osd.4 weight 1.00000",
    ]
    rule_start = next(i for i, l in enumerate(lines) if l.startswith("rule "))
    rule_body = lines[rule_start + 1 : lines.index("}", rule_start)]
    assert rule_body == [
        "id 0",
        "type replicated",
        "step take root",
        "step choose firstn 0 type osd",
        "step emit",
    ]


def test_weights_have_five_decimals():
    text = mapgen.render(mapgen.flat_map("straw2", [0.5, 1.5, 2.0]))
    weights = re.findall(r"weight (\S+)", text)
    assert weights == ["0.50000", "1.50000", "2.00000"]


def test_item_pos_rendered_when_set():
    m = mapgen.flat_map("tree", [1.0, 1.0])
    m.buckets[0].items[1] = mapgen.Item("osd.1", 0.0, pos=1)
    assert "item osd.1 weight 0.00000 pos 1" in _lines(mapgen.render(m))


def test_uniform_rejects_unequal_weights():
    with pytest.raises(ValueError):
        mapgen.flat_map("uniform", [1.0, 2.0])
    m = mapgen.flat_map("uniform", [1.0, 1.0])
    m.buckets[0].items[0] = mapgen.Item("osd.0", 2.0)
    with pytest.raises(ValueError):
        mapgen.render(m)


def test_unknown_alg_rejected():
    with pytest.raises(ValueError):
        mapgen.flat_map("straw3", [1.0, 1.0])


def test_straw_calc_version_override_only_changes_that_tunable():
    v1 = _lines(mapgen.render(mapgen.flat_map("straw", [1.0, 2.0, 1.0])))
    v0 = _lines(mapgen.render(mapgen.flat_map("straw", [1.0, 2.0, 1.0], straw_calc_version=0)))
    diff = [(a, b) for a, b in zip(v1, v0) if a != b]
    assert len(v1) == len(v0)
    assert diff == [("tunable straw_calc_version 1", "tunable straw_calc_version 0")]


def test_tree_over_64_items_raises_before_docker(monkeypatch):
    from crushrepro import crushrun

    def forbidden(*args, **kwargs):
        raise AssertionError("crushrun não pode ser chamado")

    for name in ("run_tool", "run_script", "docker_argv"):
        monkeypatch.setattr(crushrun, name, forbidden)
    with pytest.raises(ValueError, match="64"):
        mapgen.flat_map("tree", [1.0] * 65)
    m = mapgen.flat_map("tree", [1.0] * 64)
    m.buckets[0].items.append(mapgen.Item("osd.64", 1.0))
    with pytest.raises(ValueError, match="64"):
        mapgen.render(m)


def test_tree_with_64_items_is_accepted():
    m = mapgen.flat_map("tree", [1.0, 2.0] * 32)
    assert len(m.buckets[0].items) == 64
    assert "item osd.63 weight 2.00000" in mapgen.render(m)
    # o limite é só do tree
    assert len(mapgen.flat_map("straw2", [1.0] * 65).buckets[0].items) == 65
