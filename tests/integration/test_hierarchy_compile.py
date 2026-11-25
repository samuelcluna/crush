"""T9: a base da Fig. 5 e as emulações compilam no crushtool da imagem pinada (AC-1.1, AC-3.1)."""

import json
from collections import Counter

import pytest

from crushrepro import crushrun, mapgen

pytestmark = pytest.mark.docker


def _dump(tmp_path, m):
    (tmp_path / "m.txt").write_text(mapgen.render(m))
    crushrun.run_tool("crushtool", ["-c", "m.txt", "-o", "m.bin"], tmp_path)
    return json.loads(crushrun.run_tool("crushtool", ["-i", "m.bin", "--dump"], tmp_path).stdout)


@pytest.mark.parametrize("alg", ["tree", "list", "straw", "straw2"])
def test_fig5_base_compiles_and_decompiles_4_levels(tmp_path, alg):
    dump = _dump(tmp_path, mapgen.fig5_base(alg))
    assert len(dump["devices"]) == 7290
    assert Counter(b["type_name"] for b in dump["buckets"]) == {"root": 1, "row": 9, "cabinet": 81, "shelf": 729}
    assert {b["alg"] for b in dump["buckets"]} == {alg}
    [root] = [b for b in dump["buckets"] if b["name"] == "root"]
    assert root["weight"] == 7290 * 0x10000
    assert [t["name"] for t in dump["types"]] == ["osd", "shelf", "cabinet", "row", "root"]
    [rule] = dump["rules"]
    ops = [s["op"] for s in rule["steps"]]
    assert ops == ["take", "chooseleaf_firstn", "emit"]


@pytest.mark.parametrize("factory", [
    lambda: mapgen.rush_p_emulation(729, 10, "shelf"),
    lambda: mapgen.rush_t_emulation(27, 27, 10, "shelf"),
    lambda: mapgen.rush_t_emulation(27, 54, 10, "shelf"),
    lambda: mapgen.e3a_hierarchy("tree", 3),
    lambda: mapgen.rush_t_emulation(16, 32, 8, "leaf"),
], ids=["rush_p-729", "rush_t-27x27", "rush_t-27x54", "e3a-tree-d3", "rush_t-16x32"])
def test_emulations_and_e3a_compile(tmp_path, factory):
    m = factory()
    dump = _dump(tmp_path, m)
    assert len(dump["devices"]) == len(m.devices)
    assert len(dump["buckets"]) == len(m.buckets)
