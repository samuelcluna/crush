"""Métricas de distribuição (E1) e de movimentação (E2).

Fórmulas na seção "Fórmulas das métricas" da spec.
"""

from dataclasses import dataclass
from typing import Mapping, Sequence

import numpy as np
import scipy.stats

COMPATIBLE = "compatível"
NOT_COMPATIBLE = "não compatível"


@dataclass(frozen=True)
class DistributionStats:
    chi2: float
    df: int
    p_value: float
    verdict: str
    var_ratio: float
    cv: float
    max_mean: float


@dataclass(frozen=True)
class WeightGroup:
    weight: float
    n_osds: int
    mean_u: float
    min_u: float
    max_u: float


def counts_per_osd(mappings: Mapping[int, tuple[int, ...]], osd_ids: Sequence[int]) -> np.ndarray:
    """Oᵢ: número de x em que o OSD i aparece, na ordem de ``osd_ids``."""
    index = {osd: i for i, osd in enumerate(osd_ids)}
    counts = np.zeros(len(osd_ids), dtype=np.int64)
    for x, osds in mappings.items():
        for osd in osds:
            if osd not in index:
                raise ValueError(f"x {x} mapeado para OSD desconhecido {osd}")
            counts[index[osd]] += 1
    return counts


def expected_counts(weights: np.ndarray, n_entries: int, replicas: int) -> np.ndarray:
    """Eᵢ = N × R × wᵢ / W."""
    weights = np.asarray(weights, dtype=float)
    return n_entries * replicas * weights / weights.sum()


def verdict(p_value: float, alpha: float = 0.05) -> str:
    return COMPATIBLE if p_value >= alpha else NOT_COMPATIBLE


def distribution_stats(observed: np.ndarray, weights: np.ndarray, n_entries: int, replicas: int,
                       alpha: float = 0.05) -> DistributionStats:
    observed = np.asarray(observed, dtype=float)
    weights = np.asarray(weights, dtype=float)
    expected = expected_counts(weights, n_entries, replicas)
    sq = (observed - expected) ** 2
    chi2 = float(np.sum(sq / expected))
    df = len(observed) - 1
    p_value = float(scipy.stats.chi2.sf(chi2, df))
    p = weights / weights.sum()
    binomial_var = n_entries * replicas * p * (1 - p)
    u = observed / expected
    return DistributionStats(
        chi2=chi2,
        df=df,
        p_value=p_value,
        verdict=verdict(p_value, alpha),
        var_ratio=float(sq.sum() / binomial_var.sum()),
        cv=float(u.std(ddof=0) / u.mean()),
        max_mean=float(u.max() / u.mean()),
    )


def bad_mappings(mappings: Mapping[int, tuple[int, ...]], replicas: int) -> int:
    """Número de x com menos de R OSDs."""
    return sum(1 for osds in mappings.values() if len(osds) < replicas)


def by_weight(observed: np.ndarray, weights: np.ndarray, n_entries: int, replicas: int) -> list[WeightGroup]:
    """Utilização normalizada uᵢ = Oᵢ/Eᵢ agrupada por valor de peso (S-39)."""
    weights = np.asarray(weights, dtype=float)
    u = np.asarray(observed, dtype=float) / expected_counts(weights, n_entries, replicas)
    groups = []
    for w in sorted(set(weights.tolist())):
        uw = u[weights == w]
        groups.append(WeightGroup(float(w), int(uw.size), float(uw.mean()), float(uw.min()), float(uw.max())))
    return groups


@dataclass(frozen=True)
class Movement:
    moved_replicas: int
    frac_moved: float
    remapped_entries: int
    frac_remapped: float


def movement(before: Mapping[int, tuple[int, ...]], after: Mapping[int, tuple[int, ...]],
             replicas: int) -> Movement:
    """Réplicas movidas = Σₓ |set(antes_x) − set(depois_x)| (D-10); remapeadas = x com conjunto diferente.

    Mudança só de ordem não conta. Réplica que falta depois conta como movida.
    """
    if before.keys() != after.keys():
        raise ValueError("os dois mapeamentos precisam ter os mesmos x")
    moved = remapped = 0
    for x, osds in before.items():
        old, new = set(osds), set(after[x])
        moved += len(old - new)
        remapped += old != new
    n = len(before)
    return Movement(moved, moved / (n * replicas), remapped, remapped / n)


def _delta_and_totals(w_before: Mapping[int, float], w_after: Mapping[int, float]) -> tuple[float, float, float]:
    devices = set(w_before) | set(w_after)
    delta = sum(abs(w_after.get(d, 0.0) - w_before.get(d, 0.0)) for d in devices)
    return delta, sum(w_before.values()), sum(w_after.values())


def m_optimal(w_before: Mapping[int, float], w_after: Mapping[int, float]) -> float:
    """Δw / max(W, W') (Seção 4.2; S-7)."""
    delta, total_before, total_after = _delta_and_totals(w_before, w_after)
    return delta / max(total_before, total_after)


def tv_optimal(w_before: Mapping[int, float], w_after: Mapping[int, float]) -> float:
    """½ · Σᵢ |wᵢ/W − w'ᵢ/W'|: o mínimo de réplicas que precisam mudar (S-7)."""
    _, total_before, total_after = _delta_and_totals(w_before, w_after)
    devices = set(w_before) | set(w_after)
    return 0.5 * sum(abs(w_before.get(d, 0.0) / total_before - w_after.get(d, 0.0) / total_after)
                     for d in devices)


def movement_factor(mv: Movement, optimal: float) -> float:
    """frac_moved / ótimo; vale 1 quando a movimentação é a mínima."""
    return mv.frac_moved / optimal
