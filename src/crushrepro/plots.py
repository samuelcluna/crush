"""Gráficos dos experimentos, em PNG a 300 dpi (S-10).

Tamanho padrão de 3,4 in × 2,5 in (``params/common.yaml``), para
``\\includegraphics[width=\\linewidth]{...png}`` no artigo.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from crushrepro.config import load_common  # noqa: E402

SERIES_1 = "#2a78d6"        # slot 1 da paleta categórica (modo claro)
INK_SECONDARY = "#52514e"   # linhas de referência e valores esperados
BAND = "#d9d8d4"            # faixa de ±2σ
GRID = "#e6e5e1"
P_FLOOR = 1e-6             # piso do eixo do p-valor no resumo do E1

STYLE = {
    "font.size": 6,
    "axes.titlesize": 6,
    "axes.labelsize": 6,
    "xtick.labelsize": 5,
    "ytick.labelsize": 5,
    "legend.fontsize": 5,
    "axes.edgecolor": INK_SECONDARY,
    "axes.linewidth": 0.5,
    "xtick.color": INK_SECONDARY,
    "ytick.color": INK_SECONDARY,
    "xtick.major.width": 0.5,
    "ytick.major.width": 0.5,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.4,
    "legend.frameon": False,
}


def _figure_spec() -> dict:
    return load_common()["figure"]


def _new_figure(ncols: int = 1, **kwargs):
    spec = _figure_spec()
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, ncols, figsize=(spec["width_in"], spec["height_in"]),
                                 layout="constrained", **kwargs)
    return fig, axes


def save_png(fig, path: Path) -> None:
    """Fixa o tamanho de ``params/common.yaml`` e grava PNG com dpi = 300."""
    spec = _figure_spec()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.set_size_inches(spec["width_in"], spec["height_in"])
    with plt.rc_context(STYLE):
        fig.savefig(path, dpi=spec["dpi"], format="png")


def _read_csv(path: Path) -> list[dict]:
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def plot_e1_scenario(csv_path: Path, out_path: Path):
    """Observado por OSD e, para cada valor de peso, o esperado com a faixa de ±2σ.

    A binomial é b(N·R, wᵢ/W). Como o esperado só depende do peso, cada valor de peso
    vira uma linha horizontal que cobre os OSDs com esse peso.
    """
    rows = _read_csv(csv_path)
    osd = np.array([int(r["osd_id"]) for r in rows])
    observed = np.array([int(r["observed"]) for r in rows])
    weight = np.array([float(r["weight"]) for r in rows])
    expected = np.array([float(r["expected"]) for r in rows])
    placements = expected.sum()                      # N × R
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        for i, w in enumerate(sorted(set(weight.tolist()))):
            group = weight == w
            e = float(expected[group][0])
            sigma = float(np.sqrt(e * (1 - e / placements)))
            span = [osd[group].min() - 0.5, osd[group].max() + 0.5]
            ax.fill_between(span, e - 2 * sigma, e + 2 * sigma, color=BAND, linewidth=0,
                            label="±2σ binomial" if i == 0 else None)
            ax.plot(span, [e, e], color=INK_SECONDARY, linewidth=0.8, linestyle="-",
                    label="esperado (N·R·wᵢ/W)" if i == 0 else None)
        ax.plot(osd, observed, linestyle="none", marker="o", markersize=2.5 if len(osd) <= 100 else 1,
                color=SERIES_1, markeredgewidth=0, label="observado")
        ax.set_xlabel("OSD")
        ax.set_ylabel("réplicas por OSD")
        ax.set_title(rows[0]["scenario_id"])
        ax.set_ylim(bottom=0)
        ax.legend(loc="lower right", ncols=3)
        save_png(fig, out_path)
    return fig


def _fmt_p(p: float) -> str:
    return f"p = {p:.1e}".replace(".", ",")


def plot_e1_summary(csv_path: Path, out_path: Path, alpha: float = 0.05):
    """p-valor do χ² (com a linha em α) e razão de variâncias por cenário, em painéis separados.

    O eixo do p-valor tem piso em ``P_FLOOR``. Um ponto abaixo do piso aparece na borda,
    com o marcador ``<`` e o valor real escrito ao lado.
    """
    rows = _read_csv(csv_path)
    ids = [r["scenario_id"] for r in rows]
    y = np.arange(len(ids))
    p = np.array([float(r["p_value"]) for r in rows])
    var_ratio = np.array([float(r["var_ratio"]) for r in rows])
    off = p < P_FLOOR
    with plt.rc_context(STYLE):
        fig, (p_ax, v_ax) = _new_figure(ncols=2, sharey=True)
        p_ax.plot(p[~off], y[~off], linestyle="none", marker="o", markersize=3, color=SERIES_1,
                  markeredgewidth=0)
        p_ax.plot(np.full(off.sum(), P_FLOOR), y[off], linestyle="none", marker="<", markersize=4,
                  color=SERIES_1, markeredgewidth=0)
        for yi, pi in zip(y[off], p[off]):
            p_ax.annotate(_fmt_p(pi), (P_FLOOR, yi), xytext=(4, 0), textcoords="offset points",
                          va="center", fontsize=5, color=INK_SECONDARY)
        p_ax.axvline(alpha, color=INK_SECONDARY, linewidth=0.8, linestyle="--",
                     label=f"α = {alpha:g}".replace(".", ","))
        p_ax.set_xscale("log")
        p_ax.set_xlim(P_FLOOR / 2, 2)
        p_ax.set_xlabel("p-valor do χ²")
        p_ax.set_yticks(y, labels=ids)
        p_ax.set_ylim(len(ids) - 0.5, -0.5)   # primeiro cenário no topo
        p_ax.legend(loc="lower left", bbox_to_anchor=(0, 1), borderaxespad=0.2)
        v_ax.plot(var_ratio, y, linestyle="none", marker="o", markersize=3, color=SERIES_1,
                  markeredgewidth=0)
        v_ax.axvline(1.0, color=INK_SECONDARY, linewidth=0.8, linestyle="--", label="binomial = 1")
        v_ax.set_xscale("log")
        v_ax.set_xlabel("variância obs. / esperada")
        v_ax.legend(loc="lower left", bbox_to_anchor=(0, 1), borderaxespad=0.2)
        save_png(fig, out_path)
    return fig


def plot_e1(results_dir: Path) -> list[Path]:
    """Um PNG por cenário e o PNG de resumo, a partir dos CSVs do E1."""
    results_dir = Path(results_dir)
    written = []
    for csv_path in sorted(results_dir.glob("*.csv")):
        if csv_path.name in ("e1_summary.csv", "e1_by_weight.csv"):
            continue
        out = results_dir / f"fig_e1_{csv_path.stem}.png"
        plt.close(plot_e1_scenario(csv_path, out))
        written.append(out)
    out = results_dir / "fig_e1_summary.png"
    plt.close(plot_e1_summary(results_dir / "e1_summary.csv", out))
    written.append(out)
    return written
