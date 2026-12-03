"""T7: gráficos do E1 em PNG a 300 dpi (AC-2.5, S-10)."""

import shutil
import subprocess
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from crushrepro import config, plots  # noqa: E402

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "e1"


def _dpi(path: Path) -> tuple[float, float]:
    with Image.open(path) as img:
        return img.info["dpi"], img.size


def test_save_png_sets_size_3_4x2_5_inches(tmp_path):
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.plot([0, 1], [0, 1])
    out = tmp_path / "sub" / "f.png"
    plots.save_png(fig, out)
    assert tuple(fig.get_size_inches()) == pytest.approx((3.4, 2.5))
    dpi, size = _dpi(out)
    assert dpi == pytest.approx((300, 300), abs=0.01)
    assert size == (1020, 750)
    plt.close(fig)


def test_plot_e1_scenario_writes_png_300dpi(tmp_path):
    out = tmp_path / "fig_e1_straw2-n10-het.png"
    fig = plots.plot_e1_scenario(FIXTURES / "straw2-n10-het.csv", out)
    dpi, size = _dpi(out)
    assert dpi == pytest.approx((300, 300), abs=0.01)
    assert size == (1020, 750)
    [ax] = fig.axes
    assert ax.get_xlabel() and ax.get_ylabel()
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert any("observado" in t for t in labels) and any("esperado" in t for t in labels)
    assert any("2σ" in t for t in labels)
    plt.close(fig)


def test_plot_e1_summary_has_alpha_line(tmp_path):
    out = tmp_path / "fig_e1_summary.png"
    fig = plots.plot_e1_summary(FIXTURES / "e1_summary.csv", out, alpha=0.05)
    assert out.exists()
    p_ax = fig.axes[0]
    assert p_ax.get_xscale() == "log"
    alpha_lines = [l for l in p_ax.get_lines() if set(l.get_xdata()) == {0.05}]
    assert len(alpha_lines) == 1
    assert [t.get_text() for t in p_ax.get_yticklabels()] == ["straw2-n10-hom", "straw2-n10-het"]
    plt.close(fig)


def test_plot_e1_writes_all_figures(tmp_path):
    results = tmp_path / "e1"
    shutil.copytree(FIXTURES, results)
    subprocess.run([sys.executable, "-m", "crushrepro", "plot", "e1", "--results", str(results)],
                   check=True, cwd=config.REPO_ROOT)
    pngs = sorted(p.name for p in results.glob("*.png"))
    assert pngs == ["fig_e1_straw2-n10-het.png", "fig_e1_straw2-n10-hom.png", "fig_e1_summary.png"]


def test_plot_e1_summary_marks_off_scale_p_values(tmp_path):
    text = (FIXTURES / "e1_summary.csv").read_text()
    lines = text.splitlines()
    fields = lines[2].split(",")
    fields[8] = "1.4256197671958157e-108"   # p_value
    fields[10] = "53.17"                    # var_ratio
    lines[2] = ",".join(fields)
    csv_path = tmp_path / "e1_summary.csv"
    csv_path.write_text("\n".join(lines) + "\n")
    fig = plots.plot_e1_summary(csv_path, tmp_path / "s.png", alpha=0.05)
    p_ax, v_ax = fig.axes
    assert p_ax.get_xlim()[0] >= 1e-7
    assert any("1,4e-108" in t.get_text() for t in p_ax.texts)
    assert v_ax.get_xscale() == "log"
    plt.close(fig)


def test_plot_e1_scenario_expected_is_one_line_per_weight(tmp_path):
    fig = plots.plot_e1_scenario(FIXTURES / "straw2-n10-het.csv", tmp_path / "s.png")
    [ax] = fig.axes
    expected_lines = [l for l in ax.get_lines() if l.get_linestyle() == "-"]
    assert sorted({tuple(l.get_ydata()) for l in expected_lines}) == [(200.0, 200.0), (400.0, 400.0)]
    plt.close(fig)
