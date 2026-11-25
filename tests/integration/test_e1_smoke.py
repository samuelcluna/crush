"""T6: E1 reduzido de ponta a ponta na imagem pinada (AC-2.1, AC-2.2, AC-2.3, AC-11.1, AC-12.2)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, meta

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e1.yaml"


def _run(out):
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e1", "--params", str(SMOKE), "--out", str(out)],
                   check=True, cwd=config.REPO_ROOT)


def _rows(path):
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def test_e1_smoke_writes_csvs_with_schema(tmp_path):
    _run(tmp_path)
    for sid in ("straw2-n10-hom", "straw2-n10-het"):
        header, rows = _rows(tmp_path / f"{sid}.csv")
        assert header == ["scenario_id", "osd_id", "weight", "observed", "expected"]
        assert [int(r["osd_id"]) for r in rows] == list(range(10))
        assert {r["scenario_id"] for r in rows} == {sid}
        assert sum(int(r["observed"]) for r in rows) == 1000 * 3
        assert sum(float(r["expected"]) for r in rows) == pytest.approx(3000)

    header, rows = _rows(tmp_path / "e1_summary.csv")
    assert header == ["scenario_id", "alg", "n_osds", "weights_profile", "n_entries", "replicas", "chi2", "df",
                      "p_value", "verdict", "var_ratio", "cv", "max_mean", "bad_mappings"]
    assert [r["scenario_id"] for r in rows] == ["straw2-n10-hom", "straw2-n10-het"]
    for r in rows:
        assert r["verdict"] in ("compatível", "não compatível")
        assert (r["verdict"] == "compatível") == (float(r["p_value"]) >= 0.05)
        assert (r["n_entries"], r["replicas"], r["df"], r["bad_mappings"]) == ("1000", "3", "9", "0")

    header, rows = _rows(tmp_path / "e1_by_weight.csv")
    assert header == ["scenario_id", "weight", "n_osds", "mean_u", "min_u", "max_u"]
    assert [(r["scenario_id"], float(r["weight"]), r["n_osds"]) for r in rows] == [
        ("straw2-n10-het", 1.0, "5"), ("straw2-n10-het", 2.0, "5"), ("straw2-n10-hom", 1.0, "10")]

    m = json.loads((tmp_path / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS)
    assert m["experiment"] == "e1" and m["n_entries"] == 1000 and m["x_max"] == 999
    assert m["tunables"]["profile"] == "jewel"
    assert m["ceph_version"] == config.CEPH_VERSION_STRING
    assert not list(tmp_path.glob("*.tmp"))


def test_e1_smoke_is_deterministic(tmp_path):
    _run(tmp_path / "a")
    _run(tmp_path / "b")
    names = sorted(p.name for p in (tmp_path / "a").glob("*.csv"))
    assert names == sorted(p.name for p in (tmp_path / "b").glob("*.csv"))
    assert len(names) == 4
    for name in names:
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_e1_mixed_algs_record_derived_tunable_flags(tmp_path):
    params = tmp_path / "e1.yaml"
    params.write_text(SMOKE.read_text().replace("{alg: straw2, n_osds: 10, weights: heterogeneous}",
                                                "{alg: list, n_osds: 10, weights: heterogeneous}"))
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e1", "--params", str(params), "--out",
                    str(tmp_path / "out")], check=True, cwd=config.REPO_ROOT)
    m = json.loads((tmp_path / "out" / "meta.json").read_text())
    assert m["tunables"]["profile"] == "jewel"
    assert "has_v4_buckets" not in m["tunables"]
    assert m["extra"]["tunables_by_scenario"] == {"has_v4_buckets": {"list-n10-het": 0, "straw2-n10-hom": 1}}
