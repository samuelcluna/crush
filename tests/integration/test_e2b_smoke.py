"""T13: E2b reduzido de ponta a ponta na imagem pinada (AC-4.1, AC-11.1)."""

import csv
import json
import subprocess
import sys

import pytest

from crushrepro import config, meta
from crushrepro.movement import MOVEMENT_COLUMNS

pytestmark = pytest.mark.docker

SMOKE = config.REPO_ROOT / "params" / "smoke" / "e2b.yaml"


def test_e2b_smoke_csv_schema(tmp_path):
    subprocess.run([sys.executable, "-m", "crushrepro", "run", "e2b", "--params", str(SMOKE), "--out", str(tmp_path)],
                   check=True, cwd=config.REPO_ROOT)
    with (tmp_path / "e2b.csv").open(newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == MOVEMENT_COLUMNS + ["bucket_size"]
        rows = list(reader)
    assert len(rows) == 22
    for r in rows:
        n = int(r["bucket_size"])
        expected = 1 / (n + 1) if r["op"] == "add" else 1 / n
        assert r["experiment"] == "e2b" and float(r["m_optimal"]) == pytest.approx(expected)
        assert float(r["movement_factor"]) == pytest.approx(float(r["frac_moved"]) / expected)
        assert r["bad_mappings_before"] == "0" and r["bad_mappings_after"] == "0"
    uniform = [float(r["frac_remapped"]) for r in rows if r["series"].startswith("uniform")]
    assert min(uniform) > 0.5      # uniform reembaralha quase tudo (Seção 4.2)
    m = json.loads((tmp_path / "meta.json").read_text())
    assert set(m) == set(meta.REQUIRED_FIELDS) and m["experiment"] == "e2b"
