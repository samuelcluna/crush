"""T22: `make reproduce` num clone limpo (AC-12.1, AC-12.2).

O clone é um `git clone` do repositório local. O que ainda não foi commitado (modificado ou
não rastreado, fora do .gitignore) é copiado por cima; depois do commit, essa cópia é vazia.
As saídas vão para diretórios novos, então nada pré-existente conta como resultado.
"""

import csv
import shutil
import subprocess

import pytest

from crushrepro import config

pytestmark = pytest.mark.docker

EXPECTED = {
    "e1": {"straw2-n10-hom.csv", "straw2-n10-het.csv", "e1_summary.csv", "e1_by_weight.csv", "meta.json",
           "fig_e1_straw2-n10-hom.png", "fig_e1_straw2-n10-het.png", "fig_e1_summary.png"},
    "e2a": {"e2a.csv", "meta.json", "fig_e2a_fig5.png"},
    "e2b": {"e2b.csv", "meta.json", "fig_e2b_fig6.png"},
    "e2c": {"e2c.csv", "e2c_diff.csv", "meta.json", "fig_e2c.png"},
    "e2a_pos": {"e2a_pos.csv", "meta.json"},
    "e3a": {"e3a.csv", "e3a_reps.csv", "meta.json", "fig_e3a_fig7.png"},
    "e3b": {"e3b.csv", "e3b_reps.csv", "meta.json", "fig_e3b_fig8.png"},
}


def _git(*args, cwd=config.REPO_ROOT):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


@pytest.fixture(scope="module")
def reproduced(tmp_path_factory):
    root = tmp_path_factory.mktemp("reproduce")
    clone = root / "crush"
    _git("clone", "--quiet", str(config.REPO_ROOT), str(clone))
    pending = _git("ls-files", "--modified", "--others", "--exclude-standard").split()
    for rel in pending:
        source = config.REPO_ROOT / rel
        if rel.startswith("results/") or not source.is_file():
            continue
        (clone / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, clone / rel)
    assert not (clone / ".venv").exists() and not (clone / "build").exists()
    outs = []
    for i in (1, 2):
        out = root / f"out{i}"
        run = subprocess.run(["make", "reproduce", "PARAMS_DIR=params/smoke", f"RESULTS_DIR={out}"],
                             cwd=clone, capture_output=True, text=True)
        assert run.returncode == 0, run.stdout[-2000:] + run.stderr[-2000:]
        outs.append(out)
    return outs


def test_fresh_clone_reproduce_smoke(reproduced):
    out = reproduced[0]
    for exp, names in EXPECTED.items():
        assert names <= {p.name for p in (out / exp).iterdir()}, exp


def test_reproduce_twice_e1_e2_identical(reproduced):
    first, second = reproduced
    compared = 0
    for exp in ("e1", "e2a", "e2b", "e2c", "e2a_pos"):
        for csv_path in sorted((first / exp).glob("*.csv")):
            assert csv_path.read_bytes() == (second / exp / csv_path.name).read_bytes(), csv_path.name
            compared += 1
    assert compared == 9   # 4 do E1, 1 do E2a, 1 do E2b, 2 do E2c e 1 do e2a_pos


def test_reproduce_writes_figures_manifest(reproduced):
    """R2-2: o `make reproduce` fecha com o manifesto de todos os PNGs da rodada (AC-13.3)."""
    out = reproduced[0]
    with open(out / "figures_manifest.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    pngs = sorted(f"{out.name}/{p.relative_to(out).as_posix()}" for p in out.rglob("*.png"))
    assert [r["path"] for r in rows] == pngs and len(pngs) >= 8
    assert {r["dpi"] for r in rows} == {"300"}
