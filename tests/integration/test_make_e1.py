"""T8: `make e1` reduzido gera CSVs, meta.json e PNGs (AC-12.1 parcial)."""

import subprocess

import pytest

from crushrepro import config

pytestmark = pytest.mark.docker


def test_make_e1_smoke_produces_outputs(tmp_path):
    subprocess.run(["make", "e1", "PARAMS_DIR=params/smoke", f"RESULTS_DIR={tmp_path}"],
                   cwd=config.REPO_ROOT, check=True, capture_output=True, text=True)
    out = tmp_path / "e1"
    names = {p.name for p in out.iterdir()}
    assert {"straw2-n10-hom.csv", "straw2-n10-het.csv", "e1_summary.csv", "e1_by_weight.csv",
            "meta.json"} <= names
    assert {"fig_e1_straw2-n10-hom.png", "fig_e1_straw2-n10-het.png", "fig_e1_summary.png"} <= names
