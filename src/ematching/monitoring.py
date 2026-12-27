"""Supervision : métriques techniques et dérive de la distribution des scores."""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict
from collections.abc import Sequence

import numpy as np

PSI_WARNING = 0.10
PSI_ALERT = 0.25
_EPS = 1e-4


def psi(reference: Sequence[float], current: Sequence[float], bins: int = 10) -> float:
    """Population Stability Index entre deux séries de scores comprises dans [0, 1].

    Règle usuelle : moins de 0,10 stable ; 0,10 à 0,25 à surveiller ; au-delà, alerte.
    """
    if not len(reference) or not len(current):
        raise ValueError("Les deux séries doivent être non vides")
    edges = np.linspace(0.0, 1.0, bins + 1)
    ref_share = np.histogram(np.clip(reference, 0, 1), edges)[0] / len(reference)
    cur_share = np.histogram(np.clip(current, 0, 1), edges)[0] / len(current)
    ref_share = np.maximum(ref_share, _EPS)
    cur_share = np.maximum(cur_share, _EPS)
    return float(np.sum((cur_share - ref_share) * np.log(cur_share / ref_share)))


def drift_status(value: float) -> str:
    """Interprète une valeur de PSI."""
    if value >= PSI_ALERT:
        return "alert"
    return "warning" if value >= PSI_WARNING else "stable"


def percentile(values: Sequence[float], q: float) -> float:
    """Percentile par rang le plus proche (0 si la série est vide)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(q / 100 * len(ordered)) - 1)
    return ordered[index]


class MetricsRegistry:
    """Compte les requêtes et mesure les latences par route (thread-safe)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latencies: dict[str, list[float]] = defaultdict(list)
        self._errors: dict[str, int] = defaultdict(int)
        self.started_at = time.time()

    def record(self, route: str, seconds: float, status: int) -> None:
        """Enregistre une requête terminée."""
        with self._lock:
            self._latencies[route].append(seconds)
            if status >= 500:
                self._errors[route] += 1

    def snapshot(self) -> dict[str, dict[str, float | int]]:
        """Résumé par route : volume, erreurs 5xx, latences p50 et p95 en ms."""
        with self._lock:
            return {
                route: {
                    "count": len(values),
                    "errors_5xx": self._errors[route],
                    "p50_ms": round(percentile(values, 50) * 1000, 2),
                    "p95_ms": round(percentile(values, 95) * 1000, 2),
                }
                for route, values in self._latencies.items()
            }

    @property
    def uptime_seconds(self) -> float:
        """Durée de fonctionnement."""
        return time.time() - self.started_at
