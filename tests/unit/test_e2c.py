"""T14: plano, diferenças e gráfico do E2c (AC-5.1, AC-5.2, AC-5.3, S-6, S-15)."""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from crushrepro import config, e2c, mapgen, plots  # noqa: E402

PARAMS = config.REPO_ROOT / "params" / "e2c.yaml"


def test_e2c_plan_3_series_2_scenarios_3_factors():
    plan = e2c.plan(config.load_params(PARAMS))
    assert len(plan) == 18
    assert {(p.series, p.scenario, p.factor) for p in plan} == {
        (s, sc, f) for s in ("straw_v0", "straw_v1", "straw2") for sc in ("flat", "hier") for f in (0.5, 1.5, 2.0)}
    assert {p.series: (p.alg, p.straw_calc_version) for p in plan} == {
        "straw_v0": ("straw", 0), "straw_v1": ("straw", 1), "straw2": ("straw2", 1)}


def test_e2c_base_maps():
    flat = e2c.base_map("straw_v0", "flat")
    assert flat.tunables["straw_calc_version"] == 0
    assert [i.weight for i in flat.buckets[0].items] == [1.0, 2.0] * 8
    hier = e2c.base_map("straw2", "hier")
    assert len(hier.devices) == 7290 and {b.alg for b in hier.buckets} == {"straw2"}
    changed = e2c.changed_map(hier, 0, 1.5)
    assert mapgen.device_weights(changed)[0] == 1.5
    assert sum(mapgen.device_weights(changed).values()) == 7290.5


def test_e2c_diff_abs_and_rel():
    rows = [
        {"scenario": "flat", "factor": 1.5, "series": "straw_v0", "movement_factor": 1.656, "movement_factor_tv": 1.728},
        {"scenario": "flat", "factor": 1.5, "series": "straw_v1", "movement_factor": 1.111, "movement_factor_tv": 1.160},
        {"scenario": "flat", "factor": 1.5, "series": "straw2", "movement_factor": 1.005, "movement_factor_tv": 1.048},
    ]
    diff = e2c.diff_rows(rows)
    assert [(d["scenario"], d["factor"], d["baseline"]) for d in diff] == [
        ("flat", 1.5, "straw_v0"), ("flat", 1.5, "straw_v1")]
    v0, v1 = diff
    assert v0["mf_baseline"] == 1.656 and v0["mf_straw2"] == 1.005
    assert v0["diff_abs"] == pytest.approx(0.651)
    assert v0["diff_rel"] == pytest.approx(0.651 / 1.656)
    assert v1["diff_abs"] == pytest.approx(0.106)
    assert v1["diff_rel"] == pytest.approx(0.106 / 1.111)
    assert (v0["mf_tv_baseline"], v0["mf_tv_straw2"]) == (1.728, 1.048)


def test_plot_e2c_two_panels(tmp_path):
    rows = [{"series": s, "scenario": sc, "factor": f, "movement_factor": 1 + i / 10}
            for i, s in enumerate(("straw_v0", "straw_v1", "straw2")) for sc in ("flat", "hier")
            for f in (0.5, 1.5, 2.0)]
    with (tmp_path / "e2c.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["series", "scenario", "factor", "movement_factor"])
        writer.writeheader()
        writer.writerows(rows)
    fig = plots.plot_e2c(tmp_path)
    assert len(fig.axes) == 2
    assert tuple(fig.get_size_inches()) == pytest.approx((7.0, 2.5))
    assert [len(ax.get_lines()) >= 3 for ax in fig.axes] == [True, True]
    titles = [ax.get_title() for ax in fig.axes]
    assert "plano" in titles[0] and "hierarquia" in titles[1]
    labels = " ".join(t.get_text() for t in fig.axes[0].get_legend().get_texts())
    assert "straw (v0)" in labels and "straw (v1)" in labels and "straw2" in labels
    assert (tmp_path / "fig_e2c.png").exists()
    plt.close(fig)


def test_reweight_factor_applies_to_base_weight():
    """R1-4: o novo peso é fator × peso do device no mapa base, não fator × 1,0."""
    base = mapgen.flat_map("straw2", [2.0, 1.0, 2.0, 1.0])
    changed = e2c.reweighted_map(base, 0, 1.5)
    assert changed.devices[0] == pytest.approx(3.0)
    assert mapgen.device_weights(changed)[0] == pytest.approx(3.0)
    assert e2c.reweighted_map(e2c.base_map("straw2", "flat"), 0, 0.5).devices[0] == pytest.approx(0.5)
