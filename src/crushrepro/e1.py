"""E1: distribuição dos dados por OSD e teste χ² (FR-2, QP1, Seção 4.1)."""

import csv
import io
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from crushrepro import crushrun, mapgen, mappings, meta, metrics
from crushrepro.config import load_params

PROFILE_SHORT = {"homogeneous": "hom", "heterogeneous": "het"}
SCENARIO_COLUMNS = ["scenario_id", "osd_id", "weight", "observed", "expected"]
SUMMARY_COLUMNS = ["scenario_id", "alg", "n_osds", "weights_profile", "n_entries", "replicas", "chi2", "df",
                   "p_value", "verdict", "var_ratio", "cv", "max_mean", "bad_mappings"]
BY_WEIGHT_COLUMNS = ["scenario_id", "weight", "n_osds", "mean_u", "min_u", "max_u"]
STRICT_TUNABLES = frozenset(name for name, _ in mapgen.JEWEL_TUNABLES) | {"profile"}


@dataclass(frozen=True)
class Scenario:
    alg: str
    n_osds: int
    weights_profile: str
    weights: tuple[float, ...]

    @property
    def scenario_id(self) -> str:
        return f"{self.alg}-n{self.n_osds}-{PROFILE_SHORT[self.weights_profile]}"


def _profile_weights(profile: dict, n: int) -> tuple[float, ...]:
    if set(profile) == {"all"}:
        return (float(profile["all"]),) * n
    if set(profile) == {"even_ids", "odd_ids"}:
        return tuple(float(profile["even_ids"] if i % 2 == 0 else profile["odd_ids"]) for i in range(n))
    raise ValueError(f"perfil de pesos desconhecido: {profile}")


def expand_scenarios(params: dict) -> list[Scenario]:
    profiles = params["weights_profiles"]
    scenarios = []
    for entry in params["scenarios"]:
        name = entry["weights"]
        if name not in profiles or name not in PROFILE_SHORT:
            raise ValueError(f"perfil de pesos desconhecido: {name!r}")
        scenario = Scenario(entry["alg"], int(entry["n_osds"]), name, _profile_weights(profiles[name], entry["n_osds"]))
        mapgen.flat_map(scenario.alg, scenario.weights)  # valida alg, uniform e limite do tree antes do Docker
        scenarios.append(scenario)
    return scenarios


def _csv_text(columns: list[str], rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def _write_all(out_dir: Path, files: dict[str, str]) -> None:
    """Grava tudo em .tmp e só renomeia no fim, para não deixar CSV parcial."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        (out_dir / f"{name}.tmp").write_text(text)
    for name in files:
        os.replace(out_dir / f"{name}.tmp", out_dir / name)


def merge_tunables(per_scenario: dict[str, dict]) -> tuple[dict, dict]:
    """Separa os campos de ``--dump`` iguais em todos os cenários dos que variam.

    Os tunables da spec e o ``profile`` precisam ser iguais em todos. Os indicadores
    derivados do conteúdo do mapa (por exemplo ``has_v4_buckets``, 1 só com straw2)
    podem variar e voltam por cenário.
    """
    keys = sorted(set().union(*per_scenario.values()))
    common, varying = {}, {}
    for key in keys:
        values = {sid: tunables.get(key) for sid, tunables in per_scenario.items()}
        if len({json.dumps(v) for v in values.values()}) == 1:
            common[key] = next(iter(values.values()))
        elif key in STRICT_TUNABLES:
            raise ValueError(f"tunable {key} diferente entre cenários: {values}")
        else:
            varying[key] = values
    return common, varying


def _dump_tunables(workdir: Path, name: str) -> dict:
    dump = crushrun.run_tool("crushtool", ["-i", f"{name}.bin", "--dump"], workdir).stdout
    return json.loads(dump)["tunables"]


def run(params_path: Path, out_dir: Path, workdir: Path | None = None) -> None:
    params = load_params(params_path)
    scenarios = expand_scenarios(params)
    n, r, x_min, alpha = params["n_entries"], params["replicas"], params["x_min"], params["alpha"]
    files: dict[str, str] = {}
    summary, by_weight_rows = [], []
    tunables_by_scenario: dict[str, dict] = {}
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(workdir or tmp)
        for s in scenarios:
            crush_map = mapgen.flat_map(s.alg, s.weights)
            result = mappings.compute_mappings(crush_map, r, n, workdir, x_min=x_min, name=s.scenario_id)
            tunables_by_scenario[s.scenario_id] = _dump_tunables(workdir, s.scenario_id)

            osd_ids = sorted(crush_map.devices)
            weights = np.array([crush_map.devices[i] for i in osd_ids])
            observed = metrics.counts_per_osd(result, osd_ids)
            expected = metrics.expected_counts(weights, n, r)
            stats = metrics.distribution_stats(observed, weights, n, r, alpha)
            files[f"{s.scenario_id}.csv"] = _csv_text(SCENARIO_COLUMNS, [
                {"scenario_id": s.scenario_id, "osd_id": i, "weight": float(w), "observed": int(o),
                 "expected": float(e)}
                for i, w, o, e in zip(osd_ids, weights, observed, expected)
            ])
            summary.append({
                "scenario_id": s.scenario_id, "alg": s.alg, "n_osds": s.n_osds,
                "weights_profile": s.weights_profile, "n_entries": n, "replicas": r,
                "chi2": stats.chi2, "df": stats.df, "p_value": stats.p_value, "verdict": stats.verdict,
                "var_ratio": stats.var_ratio, "cv": stats.cv, "max_mean": stats.max_mean,
                "bad_mappings": metrics.bad_mappings(result, r),
            })
            by_weight_rows += [
                {"scenario_id": s.scenario_id, "weight": g.weight, "n_osds": g.n_osds, "mean_u": g.mean_u,
                 "min_u": g.min_u, "max_u": g.max_u}
                for g in metrics.by_weight(observed, weights, n, r)
            ]
    by_weight_rows.sort(key=lambda row: (row["scenario_id"], row["weight"]))
    files["e1_summary.csv"] = _csv_text(SUMMARY_COLUMNS, summary)
    files["e1_by_weight.csv"] = _csv_text(BY_WEIGHT_COLUMNS, by_weight_rows)
    out_dir = Path(out_dir)
    # write_meta valida os campos antes de gravar: com meta incompleto, nenhum CSV é escrito.
    tunables, varying = merge_tunables(tunables_by_scenario)
    extra = {"tunables_by_scenario": varying} if varying else {}
    meta.write_meta(out_dir / "meta.json", meta.build_meta("e1", params, params_path, tunables, extra))
    _write_all(out_dir, files)
