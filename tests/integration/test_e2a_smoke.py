"""T12: E2a reduzido de ponta a ponta na imagem pinada (AC-3.2, AC-3.3, AC-11.1, AC-12.2)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, meta

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e2a.yaml"
COLUMNS = ["experiment", "series", "alg", "op", "straw_calc_version", "delta_w", "w_before", "w_after",
           "m_optimal", "tv_optimal", "n_entries", "replicas", "moved_replicas", "frac_moved", "movement_factor",
           "movement_factor_tv", "remapped_entries", "frac_remapped", "bad_mappings_before", "bad_mappings_after",
           "k", "base_devices"]


def _run(out):
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e2a", "--params", str(SMOKE), "--out", str(out)],
                   check=True, cwd=config.REPO_ROOT)


def test_e2a_smoke_csv_schema_and_determinism(tmp_path):
    _run(tmp_path / "a")
    _run(tmp_path / "b")
    a = (tmp_path / "a" / "e2a.csv").read_bytes()
    assert a == (tmp_path / "b" / "e2a.csv").read_bytes()
    with (tmp_path / "a" / "e2a.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS
        rows = list(reader)
    assert [(r["series"], r["k"]) for r in rows] == [
        (s, k) for s in ("crush-straw2-add", "crush-straw2-remove", "rush_p-add", "rush_p-remove") for k in ("10", "90")]
    for r in rows:
        k = int(r["k"])
        assert r["experiment"] == "e2a" and r["base_devices"] == "7290" and r["n_entries"] == "2000"
        assert float(r["delta_w"]) == k
        expected = k / (7290 + k) if r["op"] == "add" else k / 7290
        assert float(r["m_optimal"]) == pytest.approx(expected)
        assert float(r["tv_optimal"]) == pytest.approx(expected)
        assert float(r["movement_factor"]) == pytest.approx(float(r["frac_moved"]) / expected)
        assert int(r["moved_replicas"]) > 0
        assert float(r["frac_remapped"]) == pytest.approx(int(r["remapped_entries"]) / 2000)
        assert r["bad_mappings_before"] == "0" and r["bad_mappings_after"] == "0"
    m = json.loads((tmp_path / "a" / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS)
    assert m["experiment"] == "e2a" and m["seed"] == 20061111 and m["tunables"]["profile"] == "jewel"
