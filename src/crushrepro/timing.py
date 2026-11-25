"""Partes comuns de E3a e E3b: equivalência, medição em sequência e saídas (S-12)."""

import json
import tempfile
from pathlib import Path
from typing import Callable, Hashable, Sequence

from crushrepro import harness, mapgen, meta
from crushrepro.output import csv_text, merge_tunables, write_all

COLUMNS = ["experiment", "series", "alg", "n_devices", "depth", "bucket_size", "replicas", "n_mappings", "warmup",
           "reps", "mean_us", "std_us", "min_us", "max_us"]


def measure(points: Sequence[Hashable], build: Callable[[Hashable], mapgen.CrushMap],
            name: Callable[[Hashable], str], params: dict, kind: str, bucket_id: int | None = None,
            workdir: Path | None = None):
    """Confere a equivalência de todos os mapas e só depois mede cada um, um container por vez.

    Devolve ``[(ponto, linhas, resultado)]`` e os tunables do ``--dump`` de cada mapa.
    """
    r, n = params["replicas"], params["n_entries"]
    measured, tunables_by_map = [], {}
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(workdir or tmp)
        inputs = {}
        for p in points:
            inputs[p] = harness.check_equivalence(build(p), r, workdir, name(p), n=params["equivalence_n"])
            tunables_by_map[name(p)] = json.loads((workdir / f"{name(p)}.dump.json").read_text())["tunables"]
        for p in points:
            lines = harness.run_bench(inputs[p], kind, n, params["reps"], params["warmup"], replicas=r,
                                      bucket_id=bucket_id)
            measured.append((p, lines, harness.bench_stats(lines)))
    return measured, tunables_by_map


def result_row(experiment: str, params: dict, result: harness.BenchResult, **fields) -> dict:
    return {"experiment": experiment, **fields, "replicas": params["replicas"], "n_mappings": params["n_entries"],
            "warmup": params["warmup"], "reps": result.reps, "mean_us": result.mean_us, "std_us": result.std_us,
            "min_us": result.min_us, "max_us": result.max_us}


def rep_rows(series: str, size_column: str, size: int, lines: Sequence[harness.BenchLine]) -> list[dict]:
    return [{"series": series, size_column: size, "rep": line.rep, "warmup": int(line.warmup),
             "elapsed_ns": line.elapsed_ns, "us_per_mapping": line.us_per_mapping} for line in lines]


def write_outputs(experiment: str, params: dict, params_path: Path, out_dir: Path, rows: list[dict],
                  reps: list[dict], size_column: str, tunables_by_map: dict) -> None:
    tunables, varying = merge_tunables(tunables_by_map)
    extra = {**harness.harness_metadata(), "warmup": params["warmup"], "reps": params["reps"]}
    if varying:
        extra["tunables_by_map"] = varying
    out_dir = Path(out_dir)
    meta.write_meta(out_dir / "meta.json", meta.build_meta(experiment, params, params_path, tunables, extra))
    reps_columns = ["series", size_column, "rep", "warmup", "elapsed_ns", "us_per_mapping"]
    write_all(out_dir, {f"{experiment}.csv": csv_text(COLUMNS, rows),
                        f"{experiment}_reps.csv": csv_text(reps_columns, reps)})
