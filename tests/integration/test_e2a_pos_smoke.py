"""T37: sub-experimento de sensibilidade do E2a reduzido, na imagem pinada (esquema e determinismo)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, meta
from crushrepro.movement import MOVEMENT_COLUMNS

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e2a_pos.yaml"


def _run(out):
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e2a_pos", "--params", str(SMOKE), "--out", str(out)],
                   check=True, cwd=config.REPO_ROOT)


def test_e2a_pos_smoke_csv_schema_and_determinism(tmp_path):
    _run(tmp_path / "a")
    _run(tmp_path / "b")
    assert (tmp_path / "a" / "e2a_pos.csv").read_bytes() == (tmp_path / "b" / "e2a_pos.csv").read_bytes()
    with (tmp_path / "a" / "e2a_pos.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == MOVEMENT_COLUMNS + ["k", "base_devices", "position"]
        rows = list(reader)
    assert [(r["series"], r["position"], r["k"]) for r in rows] == [
        ("rush_p-remove", "tail", "10"), ("crush-list-add", "cab0-0", "10"), ("crush-list-add", "cab8-8", "10")]
    for r in rows:
        k = int(r["k"])
        expected = k / 7290 if r["op"] == "remove" else k / 7300
        assert r["experiment"] == "e2a_pos" and float(r["m_optimal"]) == pytest.approx(expected)
        assert r["bad_mappings_before"] == "0" and r["bad_mappings_after"] == "0"
    m = json.loads((tmp_path / "a" / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS) and m["experiment"] == "e2a_pos"
