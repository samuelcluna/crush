"""T13: plano, mapas e gráfico do E2b (AC-4.1, AC-4.2, S-9, S-23, S-41)."""

import csv
from collections import Counter

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pytest  # noqa: E402

from crushrepro import config, e2b, mapgen, plots  # noqa: E402
from crushrepro.movement import optimal  # noqa: E402

PARAMS = config.REPO_ROOT / "params" / "e2b.yaml"
SIZES = list(range(4, 65, 4))


def test_e2b_plan_tree_add_4_to_60_others_4_to_64():
    plan = e2b.plan(config.load_params(PARAMS))
    assert len(plan) == 175
    per_series = Counter(p.series for p in plan)
    assert len(per_series) == 11
    assert [p.size for p in plan if p.series == "tree-add"] == list(range(4, 61, 4))
    for series in per_series:
        if series != "tree-add":
            assert [p.size for p in plan if p.series == series] == SIZES
    assert {p.series: p.alg for p in plan}["list_tail-remove"] == "list"


def _items(m):
    return [i.name for i in m.buckets[0].items if i.weight > 0]


def test_e2b_changes_follow_series():
    base = mapgen.flat_map("list", [1.0] * 8)
    assert _items(e2b.changed_map("list_head-add", base))[-1] == "osd.8"
    assert _items(e2b.changed_map("list_head-remove", base)) == [f"osd.{i}" for i in range(7)]
    assert _items(e2b.changed_map("list_tail-remove", base)) == [f"osd.{i}" for i in range(1, 8)]
    tree = e2b.changed_map("tree-remove", mapgen.flat_map("tree", [1.0] * 8))
    assert tree.buckets[0].items[-1].weight == 0.0 and len(tree.buckets[0].items) == 8
    assert len(e2b.changed_map("uniform-add", mapgen.flat_map("uniform", [1.0] * 8)).buckets[0].items) == 9


@pytest.mark.parametrize("n", [4, 32, 64])
def test_e2b_m_optimal_add_and_remove(n):
    base = mapgen.flat_map("straw2", [1.0] * n)
    w = mapgen.device_weights(base)
    added = mapgen.device_weights(e2b.changed_map("straw2-add", base))
    removed = mapgen.device_weights(e2b.changed_map("straw2-remove", base))
    assert optimal(w, added) == pytest.approx((1 / (n + 1), 1 / (n + 1)))
    assert optimal(w, removed) == pytest.approx((1 / n, 1 / n))


def test_plot_e2b_log_y_and_x_4_to_64(tmp_path):
    rows = [{"series": s, "bucket_size": n, "movement_factor": 1 + n / 10}
            for s in e2b.SERIES for n in SIZES if not (s == "tree-add" and n == 64)]
    with (tmp_path / "e2b.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["series", "bucket_size", "movement_factor"])
        writer.writeheader()
        writer.writerows(rows)
    fig = plots.plot_e2b(tmp_path)
    [ax] = fig.axes
    assert ax.get_yscale() == "log" and ax.get_xscale() == "linear"
    assert ax.get_xlim()[0] <= 4 and ax.get_xlim()[1] >= 64
    assert "tamanho original do bucket" in ax.get_xlabel()
    assert len([l for l in ax.get_lines() if len(l.get_xdata()) >= 15]) == 11
    labels = " ".join(t.get_text() for t in ax.get_legend().get_texts())
    for word in ("uniform", "tree", "list head", "list tail", "straw", "straw2", "adição", "remoção"):
        assert word in labels
    assert (tmp_path / "fig_e2b_fig6.png").exists()
    plt.close(fig)
