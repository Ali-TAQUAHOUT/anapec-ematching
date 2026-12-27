"""Chargement du jeu de démonstration au démarrage si la base est vide.

Sur Azure App Service (plan gratuit), la base SQLite est placée sur le disque
temporaire de l'instance : elle disparaît à chaque redémarrage. Ce chargement
rend l'API utilisable immédiatement après un déploiement.
"""

from __future__ import annotations

import json
from pathlib import Path

from .context import AppContext
from .schemas import JobOffer, JobSeekerProfile


def seed_if_empty(ctx: AppContext, directory: str | None) -> int:
    """Charge offers.json et seekers.json ; retourne le nombre de documents ajoutés."""
    if not directory or ctx.store.count("offers") or ctx.store.count("seekers"):
        return 0
    root = Path(directory)
    offers = json.loads((root / "offers.json").read_text(encoding="utf-8"))
    seekers = json.loads((root / "seekers.json").read_text(encoding="utf-8"))
    for raw in offers:
        offer = ctx.clean_offer(JobOffer.model_validate(raw))
        ctx.store.upsert("offers", offer.id, offer.model_dump())
    for raw in seekers:
        seeker = ctx.clean_seeker(JobSeekerProfile.model_validate(raw))
        ctx.store.upsert("seekers", seeker.id, seeker.model_dump())
    ctx.invalidate()
    ctx.store.log_event("system", "demo.seed", str(len(offers) + len(seekers)))
    return len(offers) + len(seekers)
