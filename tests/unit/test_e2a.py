"""T12: plano, mapas e gráfico do E2a (AC-3.2, AC-3.3, AC-3.4, S-8, S-22, S-40)."""

import csv
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from crushrepro import config, e2a, mapgen, plots  # noqa: E402

PARAMS = config.REPO_ROOT / "params" / "e2a.yaml"
POINTS = [10, 30, 90, 270, 810, 2430, 7290]
SEED = 20061111


def test_e2a_plan_has_12_series_and_7_points():
    plan = e2a.plan(config.load_params(PARAMS))
    series = Counter(p.series for p in plan)
    assert sorted(series) == sorted(f"{c}-{op}" for c in ["crush-tree", "crush-list", "crush-straw", "crush-straw2",
                                                          "rush_t", "rush_p"] for op in ["add", "remove"])
    assert set(series.values()) == {7}
    assert all([p.k for p in plan if p.series == s] == POINTS for s in series)
    algs = {p.config: p.alg for p in plan}
    assert algs == {"crush-tree": "tree", "crush-list": "list", "crush-straw": "straw", "crush-straw2": "straw2",
                    "rush_t": "tree", "rush_p": "list"}


def test_e2a_removal_7290_uses_doubled_base():
    plan = e2a.plan(config.load_params(PARAMS))
    doubled = [p for p in plan if p.base == "doubled"]
    assert {(p.op, p.k) for p in doubled} == {("remove", 7290)}
    assert len(doubled) == 6
    assert {p.base_devices for p in plan if p.base == "base"} == {7290}
    assert {p.base_devices for p in doubled} == {14580}


@pytest.mark.parametrize("cfg", ["crush-list", "rush_t", "rush_p"])
def test_e2a_point_maps(cfg):
    base = e2a.base_map(cfg)
    assert len(base.devices) == 7290
    added = e2a.changed_map(base, "add", 90, SEED)
    assert sorted(mapgen.device_weights(added)) == list(range(7380))
    removed = e2a.changed_map(base, "remove", 90, SEED)
    assert len(mapgen.device_weights(removed)) == 7200
    doubled = e2a.doubled_map(base)
    assert len(mapgen.device_weights(doubled)) == 14580
    halved = e2a.changed_map(doubled, "remove", 7290, SEED)
    assert sorted(mapgen.device_weights(halved)) == list(range(7290, 14580))


def test_e2a_m_optimal_matches_spec():
    base = mapgen.device_weights(e2a.base_map("crush-straw2"))
    for k in (10, 2430):
        after = mapgen.device_weights(e2a.changed_map(e2a.base_map("crush-straw2"), "add", k, SEED))
        assert e2a.optimal(base, after) == pytest.approx((k / (7290 + k), k / (7290 + k)))


def _write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["series", "k", "movement_factor"])
        writer.writeheader()
        writer.writerows(rows)


def test_plot_e2a_x_ticks_and_linear_y(tmp_path):
    rows = [{"series": f"{c}-{op}", "k": k, "movement_factor": 1 + i / 10}
            for c in e2a.CONFIGS for op in ("add", "remove") for i, k in enumerate(POINTS)]
    _write_csv(tmp_path / "e2a.csv", rows)
    fig = plots.plot_e2a(tmp_path)
    [ax] = fig.axes
    assert ax.get_xscale() == "log" and ax.get_yscale() == "linear"
    assert list(ax.get_xticks()) == POINTS
    assert [t.get_text() for t in ax.get_xticklabels()] == [str(k) for k in POINTS]
    assert len([l for l in ax.get_lines() if len(l.get_xdata()) == 7]) == 12
    legend_text = " ".join(t.get_text() for lg in fig.legends + [ax.get_legend()] if lg for t in lg.get_texts())
    assert "RUSH_T (emulação, dois níveis)" in legend_text and "RUSH_P (emulação)" in legend_text
    assert "adição" in legend_text and "remoção" in legend_text
    assert (tmp_path / "fig_e2a_fig5.png").exists()
    plt.close(fig)
