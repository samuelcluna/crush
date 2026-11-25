"""T15: `make e2` reduzido gera CSVs, meta.json e PNGs de E2a, E2b e E2c (AC-12.1 parcial)."""

import subprocess

import pytest

from crushrepro import config

pytestmark = pytest.mark.docker


def test_make_e2_smoke_produces_outputs(tmp_path):
    subprocess.run(["make", "e2", "PARAMS_DIR=params/smoke", f"RESULTS_DIR={tmp_path}"],
                   cwd=config.REPO_ROOT, check=True, capture_output=True, text=True)
    expected = {
        "e2a": {"e2a.csv", "meta.json", "fig_e2a_fig5.png"},
        "e2b": {"e2b.csv", "meta.json", "fig_e2b_fig6.png"},
        "e2c": {"e2c.csv", "e2c_diff.csv", "meta.json", "fig_e2c.png"},
    }
    for exp, names in expected.items():
        assert names <= {p.name for p in (tmp_path / exp).iterdir()}, exp
