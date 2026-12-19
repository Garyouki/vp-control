"""Cluster-adjusted Wilson estimate from VP-Control controllers.py (MIT)."""
import math
from typing import Any


def wilson_upper(k: float, n: float, z: float = 1.96) -> float:
    if n <= 0:
        return 1.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    r = z * math.sqrt(max(0.0, p * (1 - p) / n + z * z / (4 * n * n))) / d
    return min(1.0, c + r)


def design_effect(values_by_cluster: dict[Any, list[float]]) -> float:
    """Kish design effect 1 + (m-1)*ICC with an ANOVA ICC estimate (clipped at 0)."""

    clusters = [v for v in values_by_cluster.values() if v]
    n = sum(len(c) for c in clusters)
    k = len(clusters)
    if k < 2 or n <= k:
        return 1.0
    grand = sum(sum(c) for c in clusters) / n
    ss_between = sum(len(c) * (sum(c) / len(c) - grand) ** 2 for c in clusters)
    ss_within = sum(sum((x - sum(c) / len(c)) ** 2 for x in c) for c in clusters)
    ms_between = ss_between / (k - 1)
    ms_within = ss_within / (n - k) if n > k else 0.0
    m0 = (n - sum(len(c) ** 2 for c in clusters) / n) / (k - 1)
    denom = ms_between + (m0 - 1) * ms_within
    icc = (ms_between - ms_within) / denom if denom > 0 else 0.0
    icc = min(1.0, max(0.0, icc))
    return 1.0 + (n / k - 1) * icc


def cluster_risk_ucb(unsafe_by_cluster: dict[Any, list[float]]) -> tuple[float, float, float]:
    """Return (ucb, n_eff, point) for the unsafe rate with a cluster design effect."""

    n = sum(len(v) for v in unsafe_by_cluster.values())
    k = sum(sum(v) for v in unsafe_by_cluster.values())
    if n == 0:
        return 1.0, 0.0, float("nan")
    deff = design_effect(unsafe_by_cluster)
    n_eff = n / deff
    return wilson_upper(k / deff, n_eff), n_eff, k / n
