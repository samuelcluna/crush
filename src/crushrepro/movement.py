"""Esquema de movimentação comum a E2a, E2b e E2c (seção "CSVs" da spec)."""

from crushrepro import mapgen, metrics

MOVEMENT_COLUMNS = ["experiment", "series", "alg", "op", "straw_calc_version", "delta_w", "w_before", "w_after",
                    "m_optimal", "tv_optimal", "n_entries", "replicas", "moved_replicas", "frac_moved",
                    "movement_factor", "movement_factor_tv", "remapped_entries", "frac_remapped",
                    "bad_mappings_before", "bad_mappings_after"]


def optimal(w_before: dict[int, float], w_after: dict[int, float]) -> tuple[float, float]:
    return metrics.m_optimal(w_before, w_after), metrics.tv_optimal(w_before, w_after)


def movement_row(experiment: str, series: str, alg: str, op: str, straw_calc_version: int,
                 before: mapgen.CrushMap, after: mapgen.CrushMap, map_before: dict, map_after: dict,
                 n_entries: int, replicas: int) -> dict:
    """Uma linha do esquema de movimentação comum a E2a, E2b e E2c."""
    w_before, w_after = mapgen.device_weights(before), mapgen.device_weights(after)
    m_opt, tv_opt = optimal(w_before, w_after)
    mv = metrics.movement(map_before, map_after, replicas)
    devices = set(w_before) | set(w_after)
    return {
        "experiment": experiment, "series": series, "alg": alg, "op": op,
        "straw_calc_version": straw_calc_version,
        "delta_w": sum(abs(w_after.get(d, 0.0) - w_before.get(d, 0.0)) for d in devices),
        "w_before": sum(w_before.values()), "w_after": sum(w_after.values()),
        "m_optimal": m_opt, "tv_optimal": tv_opt, "n_entries": n_entries, "replicas": replicas,
        "moved_replicas": mv.moved_replicas, "frac_moved": mv.frac_moved,
        "movement_factor": metrics.movement_factor(mv, m_opt),
        "movement_factor_tv": metrics.movement_factor(mv, tv_opt),
        "remapped_entries": mv.remapped_entries, "frac_remapped": mv.frac_remapped,
        "bad_mappings_before": metrics.bad_mappings(map_before, replicas),
        "bad_mappings_after": metrics.bad_mappings(map_after, replicas),
    }
