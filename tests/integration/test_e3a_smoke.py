"""T20: E3a reduzido na imagem pinada (AC-6.1, AC-6.2, AC-11.1)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, harness, meta

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e3a.yaml"
COLUMNS = ["experiment", "series", "alg", "n_devices", "depth", "bucket_size", "replicas", "n_mappings", "warmup",
           "reps", "mean_us", "std_us", "min_us", "max_us"]


def test_e3a_smoke_csv_schema(tmp_path):
    harness.build_harness(config.REPO_ROOT)
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e3a", "--params", str(SMOKE), "--out", str(tmp_path)],
                   check=True, cwd=config.REPO_ROOT)
    with (tmp_path / "e3a.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == COLUMNS
        rows = list(reader)
    assert len(rows) == 12
    for r in rows:
        assert r["experiment"] == "e3a" and r["bucket_size"] == "" and r["replicas"] == "3"
        assert int(r["n_devices"]) == 8 ** int(r["depth"])
        assert (r["n_mappings"], r["warmup"], r["reps"]) == ("10000", "1", "2")
        assert 0 < float(r["min_us"]) <= float(r["mean_us"]) <= float(r["max_us"])
    with (tmp_path / "e3a_reps.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == ["series", "n_devices", "rep", "warmup", "elapsed_ns", "us_per_mapping"]
        assert len(list(reader)) == 12 * 3
    m = json.loads((tmp_path / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS) and m["experiment"] == "e3a"
    assert {"gcc_version", "cflags", "harness_sha256", "warmup", "reps"} <= set(m["extra"])
    assert m["extra"]["cflags"] == harness.CFLAGS and m["tunables"]["profile"] == "jewel"
