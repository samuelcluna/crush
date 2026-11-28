"""Sub-experimento do E2a: sensibilidade à posição (S-64, S-67; Q1 e Q2 do review parcial).

As séries do E2a não mudam. Aqui entram pontos extras para explicar as divergências da S-51:
- Q1: no RUSH_P, a remoção das shelves mais antigas, na cauda da root list (k = 10, 30 e 90);
- Q2: na base da Fig. 5 com list e com tree, uma shelf nova num cabinet fixo (cab0-0, cab4-4 e cab8-8; k = 10).
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, mappings, meta
from crushrepro.config import load_params
from crushrepro.e2a import BASE_DEVICES, SHELF_SIZE, base_map
from crushrepro.movement import MOVEMENT_COLUMNS, movement_row
from crushrepro.output import csv_text, dump_tunables, merge_tunables, write_all

__all__ = ["Point", "changed_map", "plan", "run"]

POSITIONS = ("cab0-0", "cab4-4", "cab8-8")
SERIES = {"rush_p-remove": ("rush_p", "list"), "crush-list-add": ("crush-list", "list"),
          "crush-tree-add": ("crush-tree", "tree")}
COLUMNS = MOVEMENT_COLUMNS + ["k", "base_devices", "position"]
MAX_WORKERS = 4


@dataclass(frozen=True)
class Point:
    series: str
    position: str
    k: int

    @property
    def config(self) -> str:
        return SERIES[self.series][0]

    @property
    def alg(self) -> str:
        return SERIES[self.series][1]

    @property
    def op(self) -> str:
        return "remove" if self.series.endswith("-remove") else "add"

    @property
    def name(self) -> str:
        return f"{self.series}-{self.position}-{self.k}"


def plan(params: dict) -> list[Point]:
    points = [Point("rush_p-remove", "tail", int(k)) for k in params["q1"]["k"]]
    q2 = params["q2"]
    for alg in q2["algs"]:
        series = f"crush-{alg}-add"
        if series not in SERIES:
            raise ValueError(f"alg sem série de posição: {alg!r}")
        for position in q2["positions"]:
            if position not in POSITIONS:
                raise ValueError(f"posição desconhecida: {position!r}")
            points.append(Point(series, position, int(q2["k"])))
    for p in points:
        if p.k % SHELF_SIZE or not 0 < p.k <= BASE_DEVICES:
            raise ValueError(f"k = {p.k} precisa ser múltiplo de {SHELF_SIZE} entre {SHELF_SIZE} e {BASE_DEVICES}")
    return points


def changed_map(base: mapgen.CrushMap, point: Point) -> mapgen.CrushMap:
    shelves = point.k // SHELF_SIZE
    if point.op == "remove":
        # cauda da root list = itens mais antigos (posições 0, 1, ...); remove de trás para frente
        out = base
        for position in reversed(range(shelves)):
            out = mapgen.remove_at(out, "root", position)
        return out
    return mapgen.add_shelves_to(base, point.position, shelves)


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    points = plan(params)
    n, r, x_min = params["n_entries"], params["replicas"], params["x_min"]
    bases = {cfg: base_map(cfg) for cfg in dict.fromkeys(p.config for p in points)}
    changed = {p: changed_map(bases[p.config], p) for p in points}
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(MAX_WORKERS) as pool:
        workdir = Path(workdir or tmp)

        def submit(m, name):
            return pool.submit(mappings.compute_mappings, m, r, n, workdir, x_min=x_min, name=name)

        base_jobs = {cfg: submit(m, f"{cfg}-base") for cfg, m in bases.items()}
        change_jobs = {p: submit(m, p.name) for p, m in changed.items()}
        rows = []
        for p in points:
            row = movement_row("e2a_pos", p.series, p.alg, p.op, 1, bases[p.config], changed[p],
                               base_jobs[p.config].result(), change_jobs[p].result(), n, r)
            rows.append({**row, "k": p.k, "base_devices": BASE_DEVICES, "position": p.position})
        tunables_by_config = {cfg: dump_tunables(workdir, f"{cfg}-base") for cfg in bases}
    tunables, varying = merge_tunables(tunables_by_config)
    extra = {"tunables_by_config": varying} if varying else {}
    out_dir = Path(out_dir)
    meta.write_meta(out_dir / "meta.json", meta.build_meta("e2a_pos", params, params_path, tunables, extra))
    write_all(out_dir, {"e2a_pos.csv": csv_text(COLUMNS, rows)})
