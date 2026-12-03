"""E3b: tempo de c(r, x) por tamanho de bucket (FR-7, QP3, Fig. 8).

Um único bucket ``root`` com n itens de peso 1,0; o harness mede ``crush_bucket_choose``
(o c(r, x) da implementação atual) com R = 1 (D-13). Antes, cada mapa passa pela checagem
de equivalência com o crushtool.
"""

from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, timing
from crushrepro.config import load_params

__all__ = ["ALGS", "BUCKET_ID", "Point", "build_map", "plan", "run"]

ALGS = ("uniform", "tree", "list", "straw", "straw2")
BUCKET_ID = -1


@dataclass(frozen=True)
class Point:
    alg: str
    size: int

    @property
    def name(self) -> str:
        return f"{self.alg}-n{self.size}"


def plan(params: dict) -> list[Point]:
    points = []
    for alg in params["algs"]:
        if alg not in ALGS:
            raise ValueError(f"tipo de bucket desconhecido: {alg!r}")
        points += [Point(alg, int(n)) for n in params["sizes"]]
    return points


def build_map(point: Point) -> mapgen.CrushMap:
    return mapgen.flat_map(point.alg, [1.0] * point.size)


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    measured, tunables_by_map = timing.measure(plan(params), build_map, lambda p: p.name, params, "bucket",
                                               bucket_id=BUCKET_ID, workdir=workdir)
    rows, reps = [], []
    for p, lines, result in measured:
        rows.append(timing.result_row("e3b", params, result, series=p.alg, alg=p.alg, n_devices=p.size, depth="",
                                      bucket_size=p.size))
        reps += timing.rep_rows(p.alg, "bucket_size", p.size, lines)
    timing.write_outputs("e3b", params, params_path, out_dir, rows, reps, "bucket_size", tunables_by_map)
