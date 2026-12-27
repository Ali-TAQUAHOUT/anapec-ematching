"""Routes de rapprochement, de décision humaine et de supervision."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from . import __version__
from .context import AppContext
from .drift import current_drift
from .errors import ApiError
from .explain import DISCLAIMER
from .prom import PrometheusMetrics
from .schemas import DecisionIn, JobOffer, JobSeekerProfile, PredictIn
from .security import Principal, require

TopK = Annotated[int, Query(ge=1, le=100)]
CLASS_STRONG = "adequation_forte"
CLASS_WEAK = "adequation_faible"
DRIFT_TOP = 10  # la dérive est suivie sur les 10 meilleurs profils de chaque offre


def classify(score: float, threshold: float) -> str:
    """Classe d'adéquation : une aide à la lecture, jamais une décision."""
    return CLASS_STRONG if score >= threshold else CLASS_WEAK


def build_router(ctx: AppContext, prom: PrometheusMetrics) -> APIRouter:
    """Construit le routeur de rapprochement et de supervision."""
    router = APIRouter()
    keys = ctx.settings.api_keys
    read = Depends(require(keys, "reader", "counselor", "admin"))
    counselor_only = Depends(require(keys, "counselor"))
    admin_only = Depends(require(keys, "admin"))

    def _offer(offer_id: str) -> JobOffer:
        data = ctx.store.get("offers", offer_id)
        if data is None:
            raise ApiError("OFFER_NOT_FOUND", "Offre introuvable", 404)
        return JobOffer.model_validate(data)

    def _seeker(seeker_id: str) -> JobSeekerProfile:
        data = ctx.store.get("seekers", seeker_id)
        if data is None:
            raise ApiError("SEEKER_NOT_FOUND", "Profil introuvable", 404)
        return JobSeekerProfile.model_validate(data)

    threshold = ctx.settings.threshold

    @router.get("/", tags=["supervision"])
    def home() -> dict[str, str]:
        return {"message": "API ANAPEC e-matching (prototype)", "docs": "/docs"}

    @router.get("/health", tags=["supervision"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "version": __version__,
            "model_version": ctx.matcher.model_version,
            "taxonomy_version": ctx.taxonomy.version,
            "model_source": ctx.settings.model_source,
            "model_run_id": ctx.settings.model_run_id,
        }

    @router.post("/predict", tags=["rapprochement"], dependencies=[read])
    def predict(body: PredictIn) -> dict[str, Any]:
        """Évalue un couple offre / profil fourni dans la requête (sans stockage)."""
        result = ctx.matcher.score(
            ctx.clean_seeker(body.seeker), ctx.clean_offer(body.offer)
        )
        classe = classify(result.score, threshold)
        prom.count("predict", [classe])
        return {
            "prediction": classe,
            "threshold": threshold,
            **result.model_dump(),
            "disclaimer": DISCLAIMER,
        }

    @router.get(
        "/offers/{offer_id}/matches", tags=["rapprochement"], dependencies=[read]
    )
    def matches_for_offer(offer_id: str, k: TopK = 10) -> dict[str, Any]:
        offer = _offer(offer_id)
        ranked = ctx.matcher.rank_seekers(offer, ctx.all_seekers(), max(k, DRIFT_TOP))
        ctx.store.record_scores([r.score for r in ranked[:DRIFT_TOP]])
        results = ranked[:k]
        prom.count("offre", (classify(r.score, threshold) for r in results))
        return {
            "offer_id": offer_id,
            "results": [r.model_dump() for r in results],
            "disclaimer": DISCLAIMER,
        }

    @router.get(
        "/seekers/{seeker_id}/matches", tags=["rapprochement"], dependencies=[read]
    )
    def matches_for_seeker(seeker_id: str, k: TopK = 10) -> dict[str, Any]:
        seeker = _seeker(seeker_id)
        results = ctx.matcher.rank_offers(seeker, ctx.all_offers(), k)
        prom.count("profil", (classify(r.score, threshold) for r in results))
        return {
            "seeker_id": seeker_id,
            "results": [r.model_dump() for r in results],
            "disclaimer": DISCLAIMER,
        }

    @router.post("/decisions", status_code=201, tags=["décision humaine"])
    def decide(
        body: DecisionIn, who: Annotated[Principal, counselor_only]
    ) -> dict[str, str]:
        """Seul un conseiller décide ; un motif est obligatoire pour écarter."""
        _offer(body.offer_id)
        _seeker(body.seeker_id)
        if body.decision == "ecarte" and not body.reason.strip():
            raise ApiError("REASON_REQUIRED", "Un motif est obligatoire", 422)
        ctx.store.add_decision(
            body.seeker_id, body.offer_id, body.decision, body.reason, who.actor
        )
        ctx.store.log_event(who.actor, f"decision.{body.decision}", body.offer_id)
        return {"status": "recorded"}

    @router.get(
        "/offers/{offer_id}/decisions", tags=["décision humaine"], dependencies=[read]
    )
    def decisions(offer_id: str) -> dict[str, Any]:
        _offer(offer_id)
        return {"items": ctx.store.decisions_for_offer(offer_id)}

    @router.get("/monitoring/summary", tags=["supervision"], dependencies=[admin_only])
    def summary() -> dict[str, Any]:
        return {
            "uptime_seconds": round(ctx.metrics.uptime_seconds, 1),
            "routes": ctx.metrics.snapshot(),
            "counts": {
                name: ctx.store.count(name)
                for name in ("seekers", "offers", "decisions")
            },
        }

    @router.get("/monitoring/drift", tags=["supervision"], dependencies=[admin_only])
    def drift(window: Annotated[int, Query(ge=20, le=5000)] = 200) -> dict[str, Any]:
        """Compare les scores servis récemment à la distribution de référence."""
        return current_drift(ctx, window)

    @router.get("/events", tags=["supervision"], dependencies=[admin_only])
    def events(limit: Annotated[int, Query(ge=1, le=500)] = 100) -> dict[str, Any]:
        return {"items": ctx.store.events(limit)}

    return router
