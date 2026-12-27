"""Routes du catalogue : offres, profils, import en masse depuis le SI."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response
from pydantic import ValidationError

from .context import AppContext
from .errors import ApiError
from .schemas import ImportPayload, JobOffer, JobSeekerProfile
from .security import Principal, require

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


def _save(
    ctx: AppContext, table: str, doc: JobSeekerProfile | JobOffer, actor: str
) -> bool:
    """Enregistre un document déjà nettoyé et journalise l'action."""
    created = ctx.store.upsert(table, doc.id, doc.model_dump())
    ctx.invalidate()
    verb = "create" if created else "update"
    ctx.store.log_event(actor, f"{table}.{verb}", doc.id)
    return created


def _import_items(
    ctx: AppContext, raw: list[dict[str, Any]], kind: str, actor: str
) -> dict[str, Any]:
    """Importe une liste d'objets : chaque erreur est isolée, le reste est traité."""
    model, clean, table = (
        (JobSeekerProfile, ctx.clean_seeker, "seekers")
        if kind == "seeker"
        else (JobOffer, ctx.clean_offer, "offers")
    )
    summary: dict[str, Any] = {"created": 0, "updated": 0, "rejected": []}
    for item in raw:
        item_id = str(item.get("id", "?"))
        try:
            doc = clean(model.model_validate(item))
            created = _save(ctx, table, doc, actor)
            summary["created" if created else "updated"] += 1
        except ValidationError:
            summary["rejected"].append({"id": item_id, "code": "VALIDATION_ERROR"})
        except ApiError as exc:
            summary["rejected"].append({"id": item_id, "code": exc.code})
    return summary


def build_router(ctx: AppContext) -> APIRouter:
    """Construit le routeur du catalogue."""
    router = APIRouter()
    keys = ctx.settings.api_keys
    read = Depends(require(keys, "reader", "counselor", "admin"))
    write = Depends(require(keys, "counselor", "admin"))

    @router.post("/offers", status_code=201, tags=["offres"])
    def put_offer(
        offer: JobOffer, response: Response, who: Annotated[Principal, write]
    ) -> dict[str, Any]:
        created = _save(ctx, "offers", ctx.clean_offer(offer), who.actor)
        response.status_code = 201 if created else 200
        return {"id": offer.id, "created": created}

    @router.get("/offers", tags=["offres"], dependencies=[read])
    def list_offers(limit: Limit = 50, offset: Offset = 0) -> dict[str, Any]:
        return {
            "total": ctx.store.count("offers"),
            "items": ctx.store.page("offers", limit, offset),
        }

    @router.get("/offers/{offer_id}", tags=["offres"], dependencies=[read])
    def get_offer(offer_id: str) -> dict[str, Any]:
        data = ctx.store.get("offers", offer_id)
        if data is None:
            raise ApiError("OFFER_NOT_FOUND", "Offre introuvable", 404)
        return data

    @router.delete("/offers/{offer_id}", status_code=204, tags=["offres"])
    def delete_offer(offer_id: str, who: Annotated[Principal, write]) -> Response:
        if not ctx.store.delete_offer(offer_id):
            raise ApiError("OFFER_NOT_FOUND", "Offre introuvable", 404)
        ctx.invalidate()
        ctx.store.log_event(who.actor, "offers.delete", offer_id)
        return Response(status_code=204)

    @router.post("/seekers", status_code=201, tags=["profils"])
    def put_seeker(
        profile: JobSeekerProfile, response: Response, who: Annotated[Principal, write]
    ) -> dict[str, Any]:
        created = _save(ctx, "seekers", ctx.clean_seeker(profile), who.actor)
        response.status_code = 201 if created else 200
        return {"id": profile.id, "created": created}

    @router.get("/seekers", tags=["profils"], dependencies=[read])
    def list_seekers(limit: Limit = 50, offset: Offset = 0) -> dict[str, Any]:
        return {
            "total": ctx.store.count("seekers"),
            "items": ctx.store.page("seekers", limit, offset),
        }

    @router.get("/seekers/{seeker_id}", tags=["profils"], dependencies=[read])
    def get_seeker(seeker_id: str) -> dict[str, Any]:
        data = ctx.store.get("seekers", seeker_id)
        if data is None:
            raise ApiError("SEEKER_NOT_FOUND", "Profil introuvable", 404)
        return data

    @router.delete("/seekers/{seeker_id}", status_code=204, tags=["profils"])
    def erase_seeker(seeker_id: str, who: Annotated[Principal, write]) -> Response:
        """Droit à l'effacement : profil et décisions associées supprimés."""
        if not ctx.store.delete_seeker(seeker_id):
            raise ApiError("SEEKER_NOT_FOUND", "Profil introuvable", 404)
        ctx.invalidate()
        ctx.store.log_event(who.actor, "seekers.erase", seeker_id)
        return Response(status_code=204)

    @router.post("/integration/import", tags=["intégration SI"])
    def bulk_import(
        payload: ImportPayload, who: Annotated[Principal, write]
    ) -> dict[str, Any]:
        """Import idempotent (clé = id) ; les éléments invalides sont listés."""
        return {
            "seekers": _import_items(ctx, payload.seekers, "seeker", who.actor),
            "offers": _import_items(ctx, payload.offers, "offer", who.actor),
        }

    return router
