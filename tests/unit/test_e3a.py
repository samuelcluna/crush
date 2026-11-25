"""T20: plano, mapas e gráfico do E3a (AC-6.1, AC-6.3, S-13, S-42)."""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from crushrepro import config, e3a, plots  # noqa: E402

PARAMS = config.REPO_ROOT / "params" / "e3a.yaml"
SIZES = [64, 512, 4096, 32768]


def test_e3a_plan_6_series_4_sizes():
    params = config.load_params(PARAMS)
    plan = e3a.plan(params)
    assert len(plan) == 24
    assert {p.series for p in plan} == {"crush-tree", "crush-list", "crush-straw", "crush-straw2", "rush_t", "rush_p"}
    assert sorted({p.n_devices for p in plan}) == SIZES
    assert {p.series: p.alg for p in plan} == {"crush-tree": "tree", "crush-list": "list", "crush-straw": "straw",
                                                "crush-straw2": "straw2", "rush_t": "tree", "rush_p": "list"}
    rush_t = {p.depth: e3a.build_map(p, params) for p in plan if p.series == "rush_t"}
    for depth, (groups, per_group) in {2: (2, 4), 3: (8, 8), 4: (16, 32), 5: (64, 64)}.items():
        m = rush_t[depth]
        assert m.types == ["osd", "leaf", "subtree", "root"]          # dois níveis em todos os pontos
        assert len([b for b in m.buckets if b.type_name == "subtree"]) == groups
        assert {len(b.items) for b in m.buckets if b.type_name == "subtree"} == {per_group}
        assert len(m.devices) == 8**depth


@pytest.mark.parametrize("series,depth", [("crush-straw", 3), ("rush_p", 4)])
def test_e3a_build_map_devices(series, depth):
    params = config.load_params(PARAMS)
    point = next(p for p in e3a.plan(params) if p.series == series and p.depth == depth)
    m = e3a.build_map(point, params)
    assert len(m.devices) == 8**depth
    assert m.rule.type_name == "leaf"


def test_plot_e3a_log_x_ticks_and_microseconds_label(tmp_path):
    rows = [{"series": s, "n_devices": n, "mean_us": 1 + i, "std_us": 0.1}
            for s in e3a.SERIES for i, n in enumerate(SIZES)]
    with (tmp_path / "e3a.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["series", "n_devices", "mean_us", "std_us"])
        writer.writeheader()
        writer.writerows(rows)
    fig = plots.plot_e3a(tmp_path)
    [ax] = fig.axes
    assert ax.get_xscale() == "log"
    assert ax.get_yscale() == "log"      # S-55: o RUSH_P não achata as curvas do CRUSH
    assert list(ax.get_xticks()) == SIZES
    assert [t.get_text() for t in ax.get_xticklabels()] == [str(n) for n in SIZES]
    assert "µs" in ax.get_ylabel()
    labels = " ".join(t.get_text() for t in ax.get_legend().get_texts())
    assert "RUSH_T (emulação, dois níveis)" in labels and "RUSH_P (emulação)" in labels
    assert (tmp_path / "fig_e3a_fig7.png").exists()
    plt.close(fig)
