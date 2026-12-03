"""E2c: mudança de peso, straw (v0 e v1) contra straw2 (FR-5, QP2, evolução).

Desenho em S-6 e S-15: o osd.0 (peso 1,0) passa a 0,5, 1,5 ou 2,0, num bucket plano
de 16 itens (pesos 1,0 e 2,0 alternados) e na hierarquia da Fig. 5.
"""

import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from crushrepro import mapgen, mappings, meta
from crushrepro.config import load_params
from crushrepro.movement import MOVEMENT_COLUMNS, movement_row
from crushrepro.output import csv_text, dump_tunables, merge_tunables, write_all

__all__ = ["Point", "base_map", "changed_map", "diff_rows", "plan", "run"]

SERIES_SPEC = {"straw_v0": ("straw", 0), "straw_v1": ("straw", 1), "straw2": ("straw2", 1)}
SCENARIOS = ("flat", "hier")
COLUMNS = MOVEMENT_COLUMNS + ["scenario", "factor", "device", "w_old", "w_new"]
DIFF_COLUMNS = ["scenario", "factor", "baseline", "mf_baseline", "mf_straw2", "diff_abs", "diff_rel",
                "mf_tv_baseline", "mf_tv_straw2"]
FLAT_WEIGHTS = [1.0, 2.0] * 8
MAX_WORKERS = 4


@dataclass(frozen=True)
class Point:
    series: str
    scenario: str
    factor: float

    @property
    def alg(self) -> str:
        return SERIES_SPEC[self.series][0]

    @property
    def straw_calc_version(self) -> int:
        return SERIES_SPEC[self.series][1]


def plan(params: dict) -> list[Point]:
    points = []
    for scenario in params["scenarios"]:
        if scenario not in SCENARIOS:
            raise ValueError(f"cenário desconhecido: {scenario!r}")
        for factor in params["factors"]:
            for series in params["series"]:
                if series not in SERIES_SPEC:
                    raise ValueError(f"série desconhecida: {series!r}")
                points.append(Point(series, scenario, float(factor)))
    return points


def base_map(series: str, scenario: str) -> mapgen.CrushMap:
    alg, version = SERIES_SPEC[series]
    if scenario == "flat":
        return mapgen.flat_map(alg, FLAT_WEIGHTS, straw_calc_version=version)
    return mapgen.fig5_base(alg, straw_calc_version=version)


def changed_map(base: mapgen.CrushMap, device: int, new_weight: float) -> mapgen.CrushMap:
    return mapgen.reweight(base, device, new_weight)


def reweighted_map(base: mapgen.CrushMap, device: int, factor: float) -> mapgen.CrushMap:
    """Novo peso = fator × peso do device no mapa base (R1-4; na spec, o osd.0 começa com 1,0)."""
    return changed_map(base, device, base.devices[device] * factor)


def diff_rows(rows: list[dict]) -> list[dict]:
    """straw2 contra cada straw, por cenário e fator: diff_abs = mf_base − mf_straw2; diff_rel = diff_abs / mf_base."""
    by_key = {(r["scenario"], float(r["factor"]), r["series"]): r for r in rows}
    out = []
    for scenario, factor in sorted({(r["scenario"], float(r["factor"])) for r in rows},
                                   key=lambda k: (SCENARIOS.index(k[0]), k[1])):
        straw2 = by_key.get((scenario, factor, "straw2"))
        if straw2 is None:
            continue
        for baseline in ("straw_v0", "straw_v1"):
            base = by_key.get((scenario, factor, baseline))
            if base is None:
                continue
            mf_base, mf_s2 = float(base["movement_factor"]), float(straw2["movement_factor"])
            out.append({
                "scenario": scenario, "factor": factor, "baseline": baseline,
                "mf_baseline": mf_base, "mf_straw2": mf_s2,
                "diff_abs": mf_base - mf_s2, "diff_rel": (mf_base - mf_s2) / mf_base,
                "mf_tv_baseline": float(base["movement_factor_tv"]), "mf_tv_straw2": float(straw2["movement_factor_tv"]),
            })
    return out


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    points = plan(params)
    n, r, x_min, device = params["n_entries"], params["replicas"], params["x_min"], int(params["device"])
    bases = {(p.series, p.scenario): base_map(p.series, p.scenario) for p in points}
    changed = {p: reweighted_map(bases[(p.series, p.scenario)], device, p.factor) for p in points}
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(MAX_WORKERS) as pool:
        workdir = Path(workdir or tmp)

        def submit(m, name):
            return pool.submit(mappings.compute_mappings, m, r, n, workdir, x_min=x_min, name=name)

        base_jobs = {key: submit(m, f"base-{key[0]}-{key[1]}") for key, m in bases.items()}
        change_jobs = {p: submit(m, f"{p.series}-{p.scenario}-{p.factor}") for p, m in changed.items()}
        rows = []
        for p in points:
            key = (p.series, p.scenario)
            w_old = bases[key].devices[device]
            row = movement_row("e2c", p.series, p.alg, "reweight", p.straw_calc_version, bases[key], changed[p],
                               base_jobs[key].result(), change_jobs[p].result(), n, r)
            rows.append({**row, "scenario": p.scenario, "factor": p.factor, "device": device,
                         "w_old": w_old, "w_new": changed[p].devices[device]})
        by_version: dict[int, dict] = {}
        for (series, scenario) in bases:
            version = SERIES_SPEC[series][1]
            by_version.setdefault(version, {})[f"{series}-{scenario}"] = dump_tunables(
                workdir, f"base-{series}-{scenario}")
    # no E2c, os tunables listam as duas variantes (straw_calc_version 0 e 1)
    tunables, extra = {}, {}
    for version, per_map in sorted(by_version.items()):
        common, varying = merge_tunables(per_map)
        tunables[f"straw_calc_version_{version}"] = common
        if varying:
            extra[f"tunables_by_map_v{version}"] = varying
    out_dir = Path(out_dir)
    meta.write_meta(out_dir / "meta.json", meta.build_meta("e2c", params, params_path, tunables, extra))
    write_all(out_dir, {"e2c.csv": csv_text(COLUMNS, rows), "e2c_diff.csv": csv_text(DIFF_COLUMNS, diff_rows(rows))})
