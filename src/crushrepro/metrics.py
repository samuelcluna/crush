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
