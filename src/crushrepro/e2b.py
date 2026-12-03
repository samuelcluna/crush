"""E2b: movimentação num bucket isolado (FR-4, QP2, Fig. 6).

Desenho em S-9, S-23, S-41 e S-47: um bucket com n itens de peso 1,0 e a mudança de
um item. Remoção tira o item mais novo (cabeça, último do texto), exceto em
``list_tail-remove``, que tira o mais antigo. A adição em uniform é uma reconstrução
do bucket pelo texto, porque o Ceph 19.2.7 não faz adição incremental em uniform.
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, mappings, meta
from crushrepro.config import load_params
from crushrepro.movement import MOVEMENT_COLUMNS, movement_row
from crushrepro.output import csv_text, dump_tunables, merge_tunables, write_all

__all__ = ["SERIES", "Point", "changed_map", "plan", "run"]

# série → (tipo de bucket, operação, ponta afetada)
SERIES_SPEC = {
    "uniform-add": ("uniform", "add", "head"), "uniform-remove": ("uniform", "remove", "head"),
    "tree-add": ("tree", "add", "head"), "tree-remove": ("tree", "remove", "head"),
    "list_head-add": ("list", "add", "head"), "list_head-remove": ("list", "remove", "head"),
    "list_tail-remove": ("list", "remove", "tail"),
    "straw-add": ("straw", "add", "head"), "straw-remove": ("straw", "remove", "head"),
    "straw2-add": ("straw2", "add", "head"), "straw2-remove": ("straw2", "remove", "head"),
}
SERIES = tuple(SERIES_SPEC)
COLUMNS = MOVEMENT_COLUMNS + ["bucket_size"]
MAX_WORKERS = 4


@dataclass(frozen=True)
class Point:
    series: str
    size: int

    @property
    def alg(self) -> str:
        return SERIES_SPEC[self.series][0]

    @property
    def op(self) -> str:
        return SERIES_SPEC[self.series][1]


def plan(params: dict) -> list[Point]:
    """Todas as séries em todos os tamanhos, menos as adições que passariam do limite do tree (S-41)."""
    points = []
    for series in params["series"]:
        if series not in SERIES_SPEC:
            raise ValueError(f"série desconhecida: {series!r}")
        for n in params["sizes"]:
            point = Point(series, int(n))
            if point.alg == "tree" and point.op == "add" and n + 1 > mapgen.TREE_MAX_ITEMS:
                continue
            points.append(point)
    return points


def changed_map(series: str, base: mapgen.CrushMap) -> mapgen.CrushMap:
    _, op, end = SERIES_SPEC[series]
    if op == "add":
        return mapgen.add_item(base, "root", 1.0)
    return mapgen.remove_item(base, "root", end)


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    points = plan(params)
    n_entries, r, x_min = params["n_entries"], params["replicas"], params["x_min"]
    bases = {(p.alg, p.size): mapgen.flat_map(p.alg, [1.0] * p.size) for p in points}
    changed = {p: changed_map(p.series, bases[(p.alg, p.size)]) for p in points}
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(MAX_WORKERS) as pool:
        workdir = Path(workdir or tmp)

        def submit(m, name):
            return pool.submit(mappings.compute_mappings, m, r, n_entries, workdir, x_min=x_min, name=name)

        base_jobs = {key: submit(m, f"base-{key[0]}-{key[1]}") for key, m in bases.items()}
        change_jobs = {p: submit(m, f"{p.series}-{p.size}") for p, m in changed.items()}
        base_maps = {key: job.result() for key, job in base_jobs.items()}
        rows = []
        for p in points:
            row = movement_row("e2b", p.series, p.alg, p.op, 1, bases[(p.alg, p.size)], changed[p],
                               base_maps[(p.alg, p.size)], change_jobs[p].result(), n_entries, r)
            rows.append({**row, "bucket_size": p.size})
        smallest = {}
        for alg, size in sorted(bases):
            smallest.setdefault(alg, size)
        tunables_by_alg = {alg: dump_tunables(workdir, f"base-{alg}-{size}") for alg, size in smallest.items()}
    tunables, varying = merge_tunables(tunables_by_alg)
    extra = {"tunables_by_alg": varying} if varying else {}
    out_dir = Path(out_dir)
    meta.write_meta(out_dir / "meta.json", meta.build_meta("e2b", params, params_path, tunables, extra))
    write_all(out_dir, {"e2b.csv": csv_text(COLUMNS, rows)})
