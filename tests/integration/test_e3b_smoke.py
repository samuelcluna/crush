"""T21: E3b reduzido na imagem pinada (AC-7.1, AC-11.1)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, harness, meta

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e3b.yaml"
COLUMNS = ["experiment", "series", "alg", "n_devices", "depth", "bucket_size", "replicas", "n_mappings", "warmup",
           "reps", "mean_us", "std_us", "min_us", "max_us"]


def test_e3b_smoke_csv_schema(tmp_path):
    harness.build_harness(config.REPO_ROOT)
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e3b", "--params", str(SMOKE), "--out", str(tmp_path)],
                   check=True, cwd=config.REPO_ROOT)
    with (tmp_path / "e3b.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS
        rows = list(reader)
    assert len(rows) == 10
    for r in rows:
        assert r["experiment"] == "e3b" and r["depth"] == "" and r["replicas"] == "1"
        assert r["series"] == r["alg"] and r["n_devices"] == r["bucket_size"]
        assert 0 < float(r["min_us"]) <= float(r["mean_us"]) <= float(r["max_us"])
    with (tmp_path / "e3b_reps.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == ["series", "bucket_size", "rep", "warmup", "elapsed_ns", "us_per_mapping"]
        assert len(list(reader)) == 10 * 3
    m = json.loads((tmp_path / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS) and m["experiment"] == "e3b" and m["replicas"] == 1
    assert {"gcc_version", "cflags", "harness_sha256", "warmup", "reps"} <= set(m["extra"])
