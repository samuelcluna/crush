"""T14: E2c na imagem pinada (AC-5.1, AC-5.2, AC-11.1)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, e2c, mappings, meta
from crushrepro.movement import MOVEMENT_COLUMNS

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e2c.yaml"


def test_straw_v0_and_v1_differ_on_mixed_weights(tmp_path):
    # Com só dois valores de peso (1,0 e 2,0), v0 e v1 calculam os mesmos straws. Com o osd.0 em 1,5
    # (três pesos distintos), os mapeamentos e a movimentação divergem.
    maps = {}
    for series in ("straw_v0", "straw_v1"):
        base = e2c.base_map(series, "flat")
        maps[series] = (mappings.compute_mappings(base, 3, 10000, tmp_path, name=f"{series}-base"),
                        mappings.compute_mappings(e2c.changed_map(base, 0, 1.5), 3, 10000, tmp_path,
                                                  name=f"{series}-rw"))
    (v0_base, v0_rw), (v1_base, v1_rw) = maps["straw_v0"], maps["straw_v1"]
    assert v0_base == v1_base
    assert sum(v0_rw[x] != v1_rw[x] for x in v0_rw) > 0
    from crushrepro import metrics
    assert metrics.movement(v0_base, v0_rw, 3).moved_replicas != metrics.movement(v1_base, v1_rw, 3).moved_replicas


def test_e2c_smoke_csv_schema(tmp_path):
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e2c", "--params", str(SMOKE), "--out", str(tmp_path)],
                   check=True, cwd=config.REPO_ROOT)
    with (tmp_path / "e2c.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == MOVEMENT_COLUMNS + ["scenario", "factor", "device", "w_old", "w_new"]
        rows = list(reader)
    assert len(rows) == 6
    for r in rows:
        w_new = float(r["factor"])
        assert r["op"] == "reweight" and r["device"] == "0" and float(r["w_old"]) == 1.0
        assert float(r["w_new"]) == w_new
        assert float(r["delta_w"]) == pytest.approx(abs(w_new - 1.0))
        assert float(r["m_optimal"]) == pytest.approx(abs(w_new - 1.0) / max(24.0, 23.0 + w_new))
        assert r["straw_calc_version"] == ("0" if r["series"] == "straw_v0" else "1")
    with (tmp_path / "e2c_diff.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == ["scenario", "factor", "baseline", "mf_baseline", "mf_straw2", "diff_abs",
                                     "diff_rel", "mf_tv_baseline", "mf_tv_straw2"]
        assert len(list(reader)) == 4
    m = json.loads((tmp_path / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS) and m["experiment"] == "e2c"
    assert m["tunables"]["straw_calc_version_0"]["straw_calc_version"] == 0
    assert m["tunables"]["straw_calc_version_1"]["straw_calc_version"] == 1
