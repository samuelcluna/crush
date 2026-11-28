"""T35: manifesto de figuras (AC-13.3)."""

import csv
import hashlib
import subprocess

from PIL import Image

from crushrepro import cli, config, manifest


def _png(path, size, dpi=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    kwargs = {"dpi": (dpi, dpi)} if dpi else {}
    Image.new("RGB", size, "white").save(path, **kwargs)


def _tree(tmp_path):
    results = tmp_path / "results"
    _png(results / "e2a" / "fig_e2a_fig5.png", (1020, 750), dpi=300)
    _png(results / "e1" / "fig_e1_summary.png", (2100, 750), dpi=300)
    _png(results / "e4" / "raw" / "s1" / "extra.png", (10, 5))               # sem pHYs: dpi vazio
    (results / "e1" / "chi2.csv").write_text("a,b\n")                         # não é PNG
    return results


def _read(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def test_manifest_lists_all_result_pngs_with_sha256_and_dpi(tmp_path):
    results = _tree(tmp_path)
    out = results / "figures_manifest.csv"
    cli.main(["manifest", "--results", str(results), "--out", str(out)])
    rows = _read(out)
    assert list(rows[0]) == ["path", "sha256", "width_px", "height_px", "dpi"]
    by_path = {r["path"]: r for r in rows}
    assert set(by_path) == {"results/e1/fig_e1_summary.png", "results/e2a/fig_e2a_fig5.png",
                            "results/e4/raw/s1/extra.png"}
    fig5 = by_path["results/e2a/fig_e2a_fig5.png"]
    assert fig5["sha256"] == hashlib.sha256((results / "e2a" / "fig_e2a_fig5.png").read_bytes()).hexdigest()
    assert (fig5["width_px"], fig5["height_px"], fig5["dpi"]) == ("1020", "750", "300")
    assert by_path["results/e4/raw/s1/extra.png"]["dpi"] == ""


def test_manifest_is_sorted_and_deterministic(tmp_path):
    results = _tree(tmp_path)
    first, second = tmp_path / "m1.csv", tmp_path / "m2.csv"
    manifest.write_manifest(results, first)
    manifest.write_manifest(results, second)
    assert first.read_bytes() == second.read_bytes()
    paths = [r["path"] for r in _read(first)]
    assert paths == sorted(paths)
    # o manifesto dentro de results/ não entra nele mesmo nem muda entre rodadas
    inside = results / "figures_manifest.csv"
    manifest.write_manifest(results, inside)
    before = inside.read_bytes()
    manifest.write_manifest(results, inside)
    assert inside.read_bytes() == before


def test_makefile_manifest_target_in_reproduce():
    dry = subprocess.run(["make", "-n", "manifest"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert dry.returncode == 0, dry.stderr
    assert "crushrepro manifest --results results --out results/figures_manifest.csv" in dry.stdout
    repro = subprocess.run(["make", "-n", "reproduce"], cwd=config.REPO_ROOT, capture_output=True, text=True)
    assert "manifest" in repro.stdout
