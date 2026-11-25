"""T21: plano e gráfico do E3b (AC-7.1, AC-7.2, D-13)."""

import csv

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from crushrepro import config, e3b, mapgen, plots  # noqa: E402

PARAMS = config.REPO_ROOT / "params" / "e3b.yaml"
SIZES = list(range(4, 41, 4))


def test_e3b_plan_5_algs_10_sizes_one_replica():
    params = config.load_params(PARAMS)
    plan = e3b.plan(params)
    assert len(plan) == 50
    assert {p.alg for p in plan} == {"uniform", "tree", "list", "straw", "straw2"}
    assert sorted({p.size for p in plan}) == SIZES
    assert params["replicas"] == 1
    m = e3b.build_map(plan[0])
    assert m.buckets[0].id == e3b.BUCKET_ID == -1
    assert [i.weight for i in m.buckets[0].items] == [1.0] * plan[0].size
    assert mapgen.render(m)


def test_plot_e3b_x_4_to_40(tmp_path):
    rows = [{"series": a, "bucket_size": n, "mean_us": n / 100, "std_us": 0.01} for a in e3b.ALGS for n in SIZES]
    with (tmp_path / "e3b.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["series", "bucket_size", "mean_us", "std_us"])
        writer.writeheader()
        writer.writerows(rows)
    fig = plots.plot_e3b(tmp_path)
    [ax] = fig.axes
    assert ax.get_xlim()[0] <= 4 and ax.get_xlim()[1] >= 40
    assert "tamanho do bucket" in ax.get_xlabel() and "µs" in ax.get_ylabel()
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert labels == ["uniform", "tree", "list", "straw", "straw2"]
    assert (tmp_path / "fig_e3b_fig8.png").exists()
    plt.close(fig)
