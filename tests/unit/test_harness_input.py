"""T17: conversor `crushtool --dump` → entrada do harness (AC-1.3 conforme S-12).

As fixtures são dumps reais gerados com o crushtool da imagem pinada.
"""

import copy
import json
from pathlib import Path

import pytest

from crushrepro import harness

DUMPS = Path(__file__).resolve().parents[1] / "fixtures" / "dumps"


def _dump(name):
    return json.loads((DUMPS / f"{name}.json").read_text())


def _lines(text, prefix):
    return [l.split() for l in text.splitlines() if l.startswith(prefix + " ")]


def test_dump_to_input_tunables_line():
    v1 = harness.dump_to_input(_dump("e3a_list_d3")).splitlines()
    assert v1[0] == "tunables 0 0 50 1 1 1 1 54"
    v0 = harness.dump_to_input(_dump("flat_straw_v0_16")).splitlines()
    assert v0[0] == "tunables 0 0 50 1 1 1 0 54"
    assert v1[1] == "max_devices 512"


def test_dump_to_input_buckets_children_before_parents():
    dump = _dump("e3a_rush_t_2x4")
    reordered = copy.deepcopy(dump)
    reordered["buckets"].reverse()          # pais antes dos filhos na entrada
    for d in (dump, reordered):
        seen = set()
        buckets = _lines(harness.dump_to_input(d), "bucket")
        assert len(buckets) == len(d["buckets"])
        for fields in buckets:
            children = [int(item.split(":")[0]) for item in fields[6:]]
            assert all(c >= 0 or c in seen for c in children)
            seen.add(int(fields[1]))


def test_bucket_line_fields():
    buckets = _lines(harness.dump_to_input(_dump("flat_straw_v0_16")), "bucket")
    [root] = buckets
    assert root[:6] == ["bucket", "-1", "4", "0", "1", "16"]
    assert root[6:9] == ["0:65536", "1:131072", "2:65536"]


def test_tree_items_sorted_by_pos():
    dump = _dump("flat_tree_8_removed")
    shuffled = copy.deepcopy(dump)
    shuffled["buckets"][0]["items"].reverse()
    for d in (dump, shuffled):
        [root] = _lines(harness.dump_to_input(d), "bucket")
        assert root[2] == "3"
        assert root[6:] == ["0:65536", "1:131072", "2:65536", "3:131072", "4:65536", "5:131072", "6:65536", "7:0"]


def test_rule_steps_op_codes():
    text = harness.dump_to_input(_dump("e3a_rush_t_2x4"))
    assert _lines(text, "rule") == [["rule", "0", "3"]]
    root_id = next(b["id"] for b in _dump("e3a_rush_t_2x4")["buckets"] if b["name"] == "root")
    assert _lines(text, "step") == [["step", "1", str(root_id), "0"], ["step", "6", "0", "1"], ["step", "4", "0", "0"]]
    flat = harness.dump_to_input(_dump("flat_straw_v0_16"))
    assert _lines(flat, "step") == [["step", "1", "-1", "0"], ["step", "2", "0", "0"], ["step", "4", "0", "0"]]


def test_alg_names_to_codes():
    assert harness.ALG_CODES == {"uniform": 1, "list": 2, "tree": 3, "straw": 4, "straw2": 5}
    dump = _dump("flat_straw_v0_16")
    dump["buckets"][0]["alg"] = "nova"
    with pytest.raises(ValueError):
        harness.dump_to_input(dump)
