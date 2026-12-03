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


def _new_figure(ncols: int = 1, width_in: float | None = None, **kwargs):
    spec = _figure_spec()
    with plt.rc_context(STYLE):
        fig, axes = plt.subplots(1, ncols, figsize=(width_in or spec["width_in"], spec["height_in"]),
                                 layout="constrained", **kwargs)
    return fig, axes


def save_png(fig, path: Path, width_in: float | None = None) -> None:
    """Fixa o tamanho de ``params/common.yaml`` e grava PNG com dpi = 300.

    ``width_in`` troca só a largura (o painel duplo do E2c usa ``wide_width_in``, 7,0 in).
    """
    spec = _figure_spec()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.set_size_inches(width_in or spec["width_in"], spec["height_in"])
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



# Paleta categórica de referência (modo claro), slots 1 a 6 na ordem fixa.
CATEGORICAL = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
OP_STYLE = {"add": "-", "remove": "--"}
OP_LABEL = {"add": "adição", "remove": "remoção"}
E2A_LABELS = {
    "crush-tree": "CRUSH tree", "crush-list": "CRUSH list", "crush-straw": "CRUSH straw",
    "crush-straw2": "CRUSH straw2", "rush_t": "RUSH_T (emulação, dois níveis)", "rush_p": "RUSH_P (emulação)",
}
E2A_TICKS = [10, 30, 90, 270, 810, 2430, 7290]


def plot_e2a(results_dir: Path):
    """Fig. 5: movement factor × devices adicionados ou removidos; X log com os ticks da Fig. 5, Y linear."""
    from matplotlib.lines import Line2D

    results_dir = Path(results_dir)
    rows = _read_csv(results_dir / "e2a.csv")
    series: dict[str, list[tuple[int, float]]] = {}
    for r in rows:
        series.setdefault(r["series"], []).append((int(r["k"]), float(r["movement_factor"])))
    configs = [c for c in E2A_LABELS if any(s.startswith(c + "-") for s in series)]
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        for i, cfg in enumerate(configs):
            for op in ("add", "remove"):
                points = sorted(series.get(f"{cfg}-{op}", []))
                if points:
                    ks, mf = zip(*points)
                    ax.plot(ks, mf, color=CATEGORICAL[i], linestyle=OP_STYLE[op], linewidth=0.9,
                            marker="o", markersize=2)
        ax.set_xscale("log")
        ax.set_xticks(E2A_TICKS, labels=[str(k) for k in E2A_TICKS])
        ax.minorticks_off()
        ax.set_xlabel("devices adicionados ou removidos")
        ax.set_ylabel("movement factor")
        ax.set_ylim(bottom=0)
        color_handles = [Line2D([], [], color=CATEGORICAL[i], linewidth=0.9, label=E2A_LABELS[c])
                         for i, c in enumerate(configs)]
        op_handles = [Line2D([], [], color=INK_SECONDARY, linestyle=OP_STYLE[op], linewidth=0.8,
                             label=OP_LABEL[op]) for op in ("add", "remove")]
        ax.legend(handles=color_handles + op_handles, loc="upper right", ncols=2, fontsize=4.5,
                  handlelength=2.2, columnspacing=1.0)
        save_png(fig, results_dir / "fig_e2a_fig5.png")
    return fig



# Fig. 6: uma cor por família de série, tipo de linha por operação.
E2B_FAMILIES = {"uniform": "uniform", "tree": "tree", "list_head": "list head", "list_tail": "list tail",
                "straw": "straw", "straw2": "straw2"}


def plot_e2b(results_dir: Path):
    """Fig. 6: movement factor × tamanho original do bucket (4 a 64), Y em escala log."""
    from matplotlib.lines import Line2D

    results_dir = Path(results_dir)
    series: dict[str, list[tuple[int, float]]] = {}
    for r in _read_csv(results_dir / "e2b.csv"):
        series.setdefault(r["series"], []).append((int(r["bucket_size"]), float(r["movement_factor"])))
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        for i, family in enumerate(E2B_FAMILIES):
            for op in ("add", "remove"):
                points = sorted(series.get(f"{family}-{op}", []))
                if points:
                    sizes, mf = zip(*points)
                    ax.plot(sizes, mf, color=CATEGORICAL[i], linestyle=OP_STYLE[op], linewidth=0.9,
                            marker="o", markersize=1.8)
        ax.set_yscale("log")
        ax.set_xlim(2, 66)
        ax.set_xticks(range(4, 65, 8))
        ax.set_xlabel("tamanho original do bucket")
        ax.set_ylabel("movement factor")
        handles = [Line2D([], [], color=CATEGORICAL[i], linewidth=0.9, label=label)
                   for i, label in enumerate(E2B_FAMILIES.values())]
        handles += [Line2D([], [], color=INK_SECONDARY, linestyle=OP_STYLE[op], linewidth=0.8, label=OP_LABEL[op])
                    for op in ("add", "remove")]
        ax.legend(handles=handles, loc="upper left", ncols=4, fontsize=4.5, handlelength=2.2, columnspacing=1.0)
        save_png(fig, results_dir / "fig_e2b_fig6.png")
    return fig



E2C_LABELS = {"straw_v0": "straw (v0)", "straw_v1": "straw (v1)", "straw2": "straw2"}
E2C_SCENARIOS = {"flat": "bucket plano de 16 itens", "hier": "hierarquia da Fig. 5"}


def plot_e2c(results_dir: Path):
    """Dois painéis (plano e hierarquia): movement factor × fator de peso do osd.0, por série."""
    results_dir = Path(results_dir)
    data: dict[tuple[str, str], list[tuple[float, float]]] = {}
    for r in _read_csv(results_dir / "e2c.csv"):
        data.setdefault((r["scenario"], r["series"]), []).append((float(r["factor"]), float(r["movement_factor"])))
    wide = _figure_spec()["wide_width_in"]
    with plt.rc_context(STYLE):
        fig, axes = _new_figure(ncols=2, width_in=wide, sharey=False)
        for ax, (scenario, title) in zip(axes, E2C_SCENARIOS.items()):
            for i, (series, label) in enumerate(E2C_LABELS.items()):
                points = sorted(data.get((scenario, series), []))
                if points:
                    factors, mf = zip(*points)
                    ax.plot(factors, mf, color=CATEGORICAL[i], linewidth=0.9, marker="o", markersize=2.5, label=label)
            ax.axhline(1.0, color=INK_SECONDARY, linewidth=0.6, linestyle=":")
            ax.set_xticks([0.5, 1.5, 2.0], labels=["×0,5", "×1,5", "×2,0"])
            ax.set_xlabel("novo peso do osd.0 (peso original 1,0)")
            ax.set_ylabel("movement factor")
            ax.set_ylim(bottom=0)
            ax.set_title(title)
        axes[0].legend(loc="lower left")
        save_png(fig, results_dir / "fig_e2c.png", width_in=wide)
    return fig



E3A_TICKS = [64, 512, 4096, 32768]


def plot_e3a(results_dir: Path):
    """Fig. 7: µs por mapeamento × devices; X log (64 a 32768), barras de erro de 1 desvio."""
    results_dir = Path(results_dir)
    data: dict[str, list[tuple[int, float, float]]] = {}
    for r in _read_csv(results_dir / "e3a.csv"):
        data.setdefault(r["series"], []).append((int(r["n_devices"]), float(r["mean_us"]), float(r["std_us"])))
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        for i, (series, label) in enumerate(E2A_LABELS.items()):
            points = sorted(data.get(series, []))
            if points:
                n, mean, std = zip(*points)
                ax.errorbar(n, mean, yerr=std, color=CATEGORICAL[i], linewidth=0.9, marker="o", markersize=2,
                            capsize=1.5, elinewidth=0.6, label=label)
        ax.set_xscale("log")
        ax.set_xticks(E3A_TICKS, labels=[str(n) for n in E3A_TICKS])
        ax.minorticks_off()
        ax.set_xlabel("devices no cluster")
        ax.set_yscale("log")   # S-55
        ax.set_ylabel("tempo por mapeamento (µs)")
        ax.legend(loc="upper left", fontsize=4.5)
        save_png(fig, results_dir / "fig_e3a_fig7.png")
    return fig



E3B_ALGS = ("uniform", "tree", "list", "straw", "straw2")


def plot_e3b(results_dir: Path):
    """Fig. 8: µs por chamada de c(r, x) × tamanho do bucket (4 a 40), barras de erro de 1 desvio."""
    results_dir = Path(results_dir)
    data: dict[str, list[tuple[int, float, float]]] = {}
    for r in _read_csv(results_dir / "e3b.csv"):
        data.setdefault(r["series"], []).append((int(r["bucket_size"]), float(r["mean_us"]), float(r["std_us"])))
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        for i, alg in enumerate(E3B_ALGS):
            points = sorted(data.get(alg, []))
            if points:
                n, mean, std = zip(*points)
                ax.errorbar(n, mean, yerr=std, color=CATEGORICAL[i], linewidth=0.9, marker="o", markersize=2,
                            capsize=1.5, elinewidth=0.6, label=alg)
        ax.set_xlim(2, 42)
        ax.set_xticks(range(4, 41, 4))
        ax.set_xlabel("tamanho do bucket")
        ax.set_ylabel("tempo por chamada de c(r, x) (µs)")
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper left")
        save_png(fig, results_dir / "fig_e3b_fig8.png")
    return fig



E4_ACTION_LABELS = {"add": "adição", "remove": "remoção"}
E4_XLABEL = "ação e repetição (adição do osd.5; remoção do osd.0)"


def _e4_bars(ax, labels, series, colors, names=None):
    width = 0.8 / len(series)
    for i, values in enumerate(series):
        xs = [x + (i - (len(series) - 1) / 2) * width for x in range(len(labels))]
        ax.bar(xs, values, width=width * 0.92, color=colors[i], label=names[i] if names else None)
    ax.set_xticks(range(len(labels)), labels=labels)
    ax.set_axisbelow(True)
    ax.grid(False, axis="x")


def plot_e4(results_dir: Path) -> list:
    """Fração de PGs remapeados (prevista e observada), tempo até active+clean e bytes movidos."""
    results_dir = Path(results_dir)
    rows = [r for r in _read_csv(results_dir / "e4_actions.csv") if r["action"] in E4_ACTION_LABELS]
    labels = [f"{E4_ACTION_LABELS[r['action']]}\nr{r['rep']}" for r in rows]
    figs = []
    with plt.rc_context(STYLE):
        fig, ax = _new_figure()
        _e4_bars(ax, labels, [[float(r["frac_remapped_pred"]) for r in rows],
                              [float(r["frac_remapped_obs"]) for r in rows]],
                 [CATEGORICAL[0], CATEGORICAL[1]], ["prevista", "observada"])
        ax.set_ylabel("fração de PGs remapeados")
        ax.set_xlabel(E4_XLABEL)
        ax.set_ylim(0, 1)
        ax.legend(loc="upper right")
        save_png(fig, results_dir / "fig_e4_fraction.png")
        figs.append(fig)

        fig, ax = _new_figure()
        _e4_bars(ax, labels, [[float(r["time_to_clean_s"]) for r in rows]], [CATEGORICAL[0]])
        ax.set_ylabel("tempo até active+clean (s)")
        ax.set_xlabel(E4_XLABEL)
        save_png(fig, results_dir / "fig_e4_time.png")
        figs.append(fig)

        fig, ax = _new_figure()
        _e4_bars(ax, labels, [[int(r["bytes_moved"]) / 2**20 for r in rows]], [CATEGORICAL[0]])
        ax.set_ylabel("dados movidos (MiB)")
        ax.set_xlabel(E4_XLABEL)
        save_png(fig, results_dir / "fig_e4_bytes.png")
        figs.append(fig)
    return figs


def plot_e4c(results_dir: Path):
    """E4(c): fração de PGs remapeados (prevista e observada) e tempo até active+clean, straw contra straw2.

    Usa as linhas ``reweight-straw`` e ``reweight-straw2`` do e4_actions.csv; sem elas, não gera figura.
    """
    results_dir = Path(results_dir)
    path = results_dir / "e4_actions.csv"
    if not path.is_file():
        return None
    rows = [r for r in _read_csv(path) if r["action"] in ("reweight-straw", "reweight-straw2")]
    if not rows:
        return None
    algs = ["straw", "straw2"]
    by_alg = {alg: [r for r in rows if r["action"] == f"reweight-{alg}"] for alg in algs}

    def mean(alg, column):
        values = [float(r[column]) for r in by_alg[alg]]
        return sum(values) / len(values) if values else 0.0

    with plt.rc_context(STYLE):
        fig, (frac_ax, time_ax) = _new_figure(ncols=2)
        _e4_bars(frac_ax, algs, [[mean(a, "frac_remapped_pred") for a in algs],
                                 [mean(a, "frac_remapped_obs") for a in algs]],
                 [CATEGORICAL[0], CATEGORICAL[1]], ["prevista", "observada"])
        frac_ax.set_ylabel("fração de PGs remapeados")
        frac_ax.set_ylim(0, 1)
        frac_ax.legend(loc="upper right")
        _e4_bars(time_ax, algs, [[mean(a, "time_to_clean_s") for a in algs]], [CATEGORICAL[0]])
        time_ax.set_ylabel("tempo até active+clean (s)")
        for ax in (frac_ax, time_ax):
            ax.set_xlabel("buckets host (reweight do osd.2)")
        save_png(fig, results_dir / "fig_e4c.png")
    return fig
