"""E2a: movimentação na hierarquia de 7290 devices (FR-3, QP2, Fig. 5).

Desenho em S-8, S-14, S-22, S-24 e S-40: shelves de 10 devices adicionadas em
rodízio ou removidas com seed fixo; o ponto 7290 da remoção sai do cluster dobrado.
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, mappings, meta
from crushrepro.config import load_common, load_params
from crushrepro.movement import MOVEMENT_COLUMNS, movement_row, optimal
from crushrepro.output import csv_text, dump_tunables, merge_tunables, write_all

__all__ = ["CONFIGS", "Point", "base_map", "changed_map", "doubled_map", "optimal", "plan", "run"]

CONFIGS = ("crush-tree", "crush-list", "crush-straw", "crush-straw2", "rush_t", "rush_p")
CONFIG_ALG = {"crush-tree": "tree", "crush-list": "list", "crush-straw": "straw", "crush-straw2": "straw2",
              "rush_t": "tree", "rush_p": "list"}
BASE_DEVICES = 7290
SHELF_SIZE = 10
COLUMNS = MOVEMENT_COLUMNS + ["k", "base_devices"]
MAX_WORKERS = 4


@dataclass(frozen=True)
class Point:
    config: str
    op: str
    k: int

    @property
    def series(self) -> str:
        return f"{self.config}-{self.op}"

    @property
    def alg(self) -> str:
        return CONFIG_ALG[self.config]

    @property
    def base(self) -> str:
        """O ponto 7290 da remoção sai do cluster dobrado (W' = 0 não existe)."""
        return "doubled" if self.op == "remove" and self.k == BASE_DEVICES else "base"

    @property
    def base_devices(self) -> int:
        return 2 * BASE_DEVICES if self.base == "doubled" else BASE_DEVICES


def plan(params: dict) -> list[Point]:
    points = []
    for cfg in params["configs"]:
        if cfg not in CONFIG_ALG:
            raise ValueError(f"configuração desconhecida: {cfg!r}")
        for op in params["ops"]:
            if op not in ("add", "remove"):
                raise ValueError(f"operação desconhecida: {op!r}")
            for k in params["points"]:
                if k % SHELF_SIZE or not 0 < k <= BASE_DEVICES:
                    raise ValueError(f"k = {k} precisa ser múltiplo de {SHELF_SIZE} entre 10 e {BASE_DEVICES}")
                points.append(Point(cfg, op, int(k)))
    return points


def base_map(cfg: str) -> mapgen.CrushMap:
    if cfg == "rush_t":
        return mapgen.rush_t_emulation(27, 27, SHELF_SIZE, "shelf")
    if cfg == "rush_p":
        return mapgen.rush_p_emulation(729, SHELF_SIZE, "shelf")
    return mapgen.fig5_base(CONFIG_ALG[cfg])


def doubled_map(base: mapgen.CrushMap) -> mapgen.CrushMap:
    return mapgen.add_shelves(base, BASE_DEVICES // SHELF_SIZE)


def changed_map(base: mapgen.CrushMap, op: str, k: int, seed: int) -> mapgen.CrushMap:
    shelves = k // SHELF_SIZE
    if op == "add":
        return mapgen.add_shelves(base, shelves)
    # a shelf removida é sempre sorteada entre as originais restantes
    return mapgen.remove_shelves(base, shelves, seed, originals_only=True)


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    seed = load_common()["seed"]
    points = plan(params)
    n, r, x_min = params["n_entries"], params["replicas"], params["x_min"]
    rows, tunables_by_config = [], {}
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(MAX_WORKERS) as pool:
        workdir = Path(workdir or tmp)
        for cfg in params["configs"]:
            cfg_points = [p for p in points if p.config == cfg]
            maps = {"base": base_map(cfg)}
            if any(p.base == "doubled" or (p.op == "add" and p.k == BASE_DEVICES) for p in cfg_points):
                maps["doubled"] = doubled_map(maps["base"])
            for p in cfg_points:
                if p.op == "add" and p.k == BASE_DEVICES:
                    continue                      # o mapa é o cluster dobrado
                maps[f"{p.op}-{p.k}"] = changed_map(maps[p.base], p.op, p.k, seed)
            futures = {label: pool.submit(mappings.compute_mappings, m, r, n, workdir, x_min=x_min,
                                          name=f"{cfg}-{label}")
                       for label, m in maps.items()}
            result = {label: f.result() for label, f in futures.items()}
            tunables_by_config[cfg] = dump_tunables(workdir, f"{cfg}-base")
            for p in cfg_points:
                after = "doubled" if p.op == "add" and p.k == BASE_DEVICES else f"{p.op}-{p.k}"
                row = movement_row("e2a", p.series, p.alg, p.op, 1, maps[p.base], maps[after],
                                   result[p.base], result[after], n, r)
                rows.append({**row, "k": p.k, "base_devices": p.base_devices})
    tunables, varying = merge_tunables(tunables_by_config)
    extra = {"tunables_by_config": varying} if varying else {}
    out_dir = Path(out_dir)
    meta.write_meta(out_dir / "meta.json",
                    meta.build_meta("e2a", {**params, "seed": seed}, params_path, tunables, extra))
    write_all(out_dir, {"e2a.csv": csv_text(COLUMNS, rows)})
