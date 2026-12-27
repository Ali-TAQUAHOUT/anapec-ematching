"""Explication en français d'un score, par gabarit (aucune IA générative)."""

from __future__ import annotations

import os

from .scoring import ScoreDetail

DISCLAIMER = "Indicateur d'aide à la décision : le conseiller reste seul décisionnaire."


def _join(items: list[str]) -> str:
    return ", ".join(items) if items else "aucune"


def explain(detail: ScoreDetail, min_experience: float, years: float) -> str:
    """Produit une explication lisible, avec les écarts et leurs causes."""
    parts = [
        f"Score {detail.score:.2f} sur 1.",
        f"Compétences trouvées : {_join(detail.matched)}.",
        f"Compétences non trouvées dans le profil : {_join(detail.missing)}.",
    ]
    if detail.missing_required:
        parts.append(
            f"Attention, exigences obligatoires non trouvées : "
            f"{_join(detail.missing_required)} (le score est réduit)."
        )
    for skill, have, need in detail.below_level:
        parts.append(f"{skill} : niveau {have} déclaré, niveau {need} demandé.")
    if min_experience > 0:
        parts.append(
            f"Expérience : {years:g} an(s) déclarés pour {min_experience:g} demandés."
        )
    parts.append(
        "Une compétence non trouvée signifie « non déclarée », pas « absente »."
    )
    parts.append(DISCLAIMER)
    return " ".join(parts)
