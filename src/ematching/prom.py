"""Exposition des métriques au format Prometheus (route publique /metrics).

Aucune donnée personnelle n'est exposée : seulement des compteurs, des durées et
l'identité du modèle. Chaque application a son propre registre, ce qui permet de
créer plusieurs applications dans les tests.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

from fastapi import FastAPI
from prometheus_client import (
    CollectorRegistry,
    Counter,
    Gauge,
    PlatformCollector,
    ProcessCollector,
)
from prometheus_fastapi_instrumentator import Instrumentator, metrics

from .context import AppContext
from .drift import current_drift

# Bornes serrées autour du seuil de 500 ms : le P95 estimé reste précis.
LATENCY_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.2, 0.3, 0.5, 0.75, 1, 2.5, 5)


class PrometheusMetrics:
    """Métriques métier de l'e-matching."""

    def __init__(self, ctx: AppContext) -> None:
        self.registry = CollectorRegistry()
        ProcessCollector(registry=self.registry)
        PlatformCollector(registry=self.registry)
        self.predictions = Counter(
            "ematching_predictions_total",
            "Rapprochements calculés, par route et par classe prédite",
            ["source", "classe"],
            registry=self.registry,
        )
        catalog = Gauge(
            "ematching_catalog_size",
            "Nombre de documents en base",
            ["type"],
            registry=self.registry,
        )
        for table in ("offers", "seekers", "decisions"):
            catalog.labels(type=table).set_function(
                lambda name=table: ctx.store.count(name)
            )
        Gauge(
            "ematching_score_drift_psi",
            "Dérive (PSI) des scores servis ; NaN tant que les données manquent",
            registry=self.registry,
        ).set_function(lambda: _drift_or_nan(ctx))
        Gauge(
            "ematching_model_info",
            "Modèle en service (valeur toujours égale à 1)",
            ["model_version", "source", "run_id"],
            registry=self.registry,
        ).labels(
            model_version=ctx.matcher.model_version,
            source=ctx.settings.model_source,
            run_id=ctx.settings.model_run_id,
        ).set(
            1
        )

    def count(self, source: str, classes: Iterable[str]) -> None:
        """Compte une prédiction par classe reçue."""
        for classe in classes:
            self.predictions.labels(source=source, classe=classe).inc()


def _drift_or_nan(ctx: AppContext) -> float:
    value = current_drift(ctx).get("psi")
    return math.nan if value is None else float(value)


def install_prometheus(app: FastAPI, prom: PrometheusMetrics) -> None:
    """Mesure chaque requête HTTP et publie /metrics."""
    Instrumentator(excluded_handlers=["/metrics"], registry=prom.registry).add(
        metrics.default(latency_lowr_buckets=LATENCY_BUCKETS, registry=prom.registry)
    ).instrument(app).expose(app, endpoint="/metrics", tags=["supervision"])
