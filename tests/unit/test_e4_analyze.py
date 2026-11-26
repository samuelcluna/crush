"""T27: análise offline do E4 sobre saídas reais do mini cluster 19.2.7 (AC-9.1, AC-9.2, AC-9.4, AC-9.5, AC-11.2)."""

import json
import re
from pathlib import Path

import pytest

from crushrepro import config
from crushrepro.e4 import analyze, predict

E4 = Path(__file__).resolve().parents[1] / "fixtures" / "e4"
POOL = 2


def _json(rel):
    return json.loads((E4 / rel).read_text())


def test_parse_dump_all_raw_up_acting():
    text = (E4 / "add" / "predicted.txt").read_text()
    parsed = predict.parse_dump_all(text)
    assert len(parsed) == 128 and all(pgid.startswith("2.") for pgid in parsed)
    line = next(l for l in text.splitlines() if l.startswith("2.1f "))
    sets = [tuple(int(o) for o in g.split(",") if o) for g in re.findall(r"\(\[([\d,]*)\]", line)]
    assert parsed["2.1f"] == {"raw": sets[0], "up": sets[1], "acting": sets[2]}
    with pytest.raises(ValueError):
        predict.parse_dump_all("pool 2 pg_num 128\n#osd\tcount\n")


def test_parse_pgs_brief_json_filters_pool():
    data = _json("add/pgs_before.json")
    assert any(pg["pgid"].startswith("1.") for pg in data["pg_stats"])      # o PG do .mgr existe na entrada
    pgs = analyze.parse_pgs_brief(data, POOL)
    assert len(pgs) == 128 and all(pgid.startswith("2.") for pgid in pgs)
    first = next(pg for pg in data["pg_stats"] if pg["pgid"] == "2.0")
    assert pgs["2.0"] == {"up": tuple(first["up"]), "acting": tuple(first["acting"]), "state": first["state"]}


def test_per_pg_rows_flags_remapped_by_set_and_order_only():
    before = {"2.0": (0, 2, 4), "2.1": (1, 3, 4), "2.2": (0, 3, 4)}
    pred = {"2.0": (0, 2, 4), "2.1": (3, 1, 4), "2.2": (5, 3, 4)}
    obs = {"2.0": (0, 2, 4), "2.1": (3, 1, 4), "2.2": (5, 3, 4)}
    rows = {r["pgid"]: r for r in analyze.per_pg_rows(before, pred, obs)}
    assert (rows["2.0"]["remapped_obs"], rows["2.0"]["order_only_obs"]) == (False, False)
    assert (rows["2.1"]["remapped_obs"], rows["2.1"]["order_only_obs"]) == (False, True)
    assert (rows["2.2"]["remapped_obs"], rows["2.2"]["order_only_obs"]) == (True, False)
    assert rows["2.2"]["up_before"] == "[0,3,4]" and rows["2.2"]["up_obs"] == "[5,3,4]"


def test_pred_correct_requires_ordered_equality():
    before = {"2.0": (0, 2, 4), "2.1": (1, 3, 4)}
    pred = {"2.0": (2, 0, 4), "2.1": (1, 3, 5)}
    obs = {"2.0": (0, 2, 4), "2.1": (1, 3, 5)}
    rows = {r["pgid"]: r for r in analyze.per_pg_rows(before, pred, obs)}
    assert rows["2.0"]["pred_correct"] is False      # mesmo conjunto, ordem diferente (D-14)
    assert rows["2.1"]["pred_correct"] is True


def test_rows_sorted_by_pg_seed():
    keys = ["2.a", "2.2", "2.10", "2.1f"]
    up = {k: (0, 1, 2) for k in keys}
    assert [r["pgid"] for r in analyze.per_pg_rows(up, up, up)] == ["2.2", "2.a", "2.10", "2.1f"]


def test_summary_fractions_and_n_divergent():
    before = {f"2.{i:x}": (0, 1, 2) for i in range(4)}
    pred = {"2.0": (0, 1, 2), "2.1": (3, 1, 2), "2.2": (1, 0, 2), "2.3": (4, 1, 2)}
    obs = {"2.0": (0, 1, 2), "2.1": (3, 1, 2), "2.2": (1, 0, 2), "2.3": (5, 1, 2)}
    summary = analyze.summarize(analyze.per_pg_rows(before, pred, obs))
    assert summary == {"n_pgs": 4, "frac_remapped_pred": 0.5, "frac_remapped_obs": 0.5, "n_order_only_obs": 1,
                       "n_divergent": 1}


def test_bytes_moved_sums_positive_deltas():
    before = {"nodes": [{"id": 0, "kb_used": 100}, {"id": 1, "kb_used": 200}, {"id": 5, "kb_used": 10}]}
    after = {"nodes": [{"id": 0, "kb_used": 80}, {"id": 1, "kb_used": 250}, {"id": 5, "kb_used": 60}]}
    assert analyze.bytes_moved(before, after) == 1024 * (50 + 50)
    real = analyze.bytes_moved(_json("add/osd_df_before.json"), _json("add/osd_df_after.json"))
    assert real > 0


def test_ceph_versions_match_local_image():
    versions = _json("versions.json")
    assert analyze.ceph_versions_match(versions)
    assert analyze.ceph_versions_match(versions, config.CEPH_VERSION_STRING)
    other = json.loads(json.dumps(versions).replace("19.2.7", "19.2.6"))
    assert not analyze.ceph_versions_match(other)
