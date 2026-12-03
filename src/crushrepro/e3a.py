"""E3a: tempo de mapeamento por tamanho de cluster (FR-6, QP3, Fig. 7).

Desenho em S-12, S-13, S-14 e S-42: hierarquias de buckets com 8 itens (folhas uniform),
d = 2 a 5; RUSH_P = root list com 8^(d−1) folhas; RUSH_T em dois níveis. O harness mede
``crush_do_rule`` com o workspace inicializado uma vez; antes, cada mapa passa pela
checagem de equivalência com o crushtool.
"""

from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, timing
from crushrepro.config import load_params

__all__ = ["SERIES", "Point", "build_map", "plan", "run"]

SERIES = ("crush-tree", "crush-list", "crush-straw", "crush-straw2", "rush_t", "rush_p")
SERIES_ALG = {"crush-tree": "tree", "crush-list": "list", "crush-straw": "straw", "crush-straw2": "straw2",
              "rush_t": "tree", "rush_p": "list"}
FANOUT = 8


@dataclass(frozen=True)
class Point:
    series: str
    depth: int

    @property
    def alg(self) -> str:
        return SERIES_ALG[self.series]

    @property
    def n_devices(self) -> int:
        return FANOUT**self.depth

    @property
    def name(self) -> str:
        return f"{self.series}-d{self.depth}"


def plan(params: dict) -> list[Point]:
    points = []
    for series in params["series"]:
        if series not in SERIES_ALG:
            raise ValueError(f"série desconhecida: {series!r}")
        points += [Point(series, int(d)) for d in params["depths"]]
    return points


def build_map(point: Point, params: dict) -> mapgen.CrushMap:
    if point.series == "rush_t":
        groups, per_group = params["rush_t_shapes"][point.depth]
        return mapgen.rush_t_emulation(groups, per_group, FANOUT, "leaf")
    if point.series == "rush_p":
        return mapgen.rush_p_emulation(FANOUT ** (point.depth - 1), FANOUT, "leaf")
    return mapgen.e3a_hierarchy(point.alg, point.depth)


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    measured, tunables_by_map = timing.measure(plan(params), lambda p: build_map(p, params), lambda p: p.name,
                                               params, "rule", workdir=workdir)
    rows, reps = [], []
    for p, lines, result in measured:
        rows.append(timing.result_row("e3a", params, result, series=p.series, alg=p.alg, n_devices=p.n_devices,
                                      depth=p.depth, bucket_size=""))
        reps += timing.rep_rows(p.series, "n_devices", p.n_devices, lines)
    timing.write_outputs("e3a", params, params_path, out_dir, rows, reps, "n_devices", tunables_by_map)
