"""Évaluation et réglage des poids du score (recherche sur grille).

Les composantes de chaque couple offre / profil sont calculées une seule fois ;
chaque jeu de poids ne coûte ensuite qu'un produit matriciel.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import product

import numpy as np

from .evaluation import EvalResult, Qrels, evaluate_ranker
from .matching import Matcher
from .schemas import JobOffer, JobSeekerProfile
from .scoring import COMPONENTS, REQUIRED_FLOOR, Weights, compute_score


@dataclass(frozen=True)
class PairData:
    """Composantes (offres x profils x composantes) et facteur de prudence."""

    offer_ids: list[str]
    seeker_ids: list[str]
    components: np.ndarray
    prudence: np.ndarray


def simplex_grid(step: float, parts: int = len(COMPONENTS)) -> list[tuple[float, ...]]:
    """Tous les vecteurs de `parts` poids positifs, multiples de `step`, de somme 1."""
    units = round(1 / step)
    grid = []
    for combo in product(range(units + 1), repeat=parts - 1):
        last = units - sum(combo)
        if last >= 0:
            grid.append(tuple(round(c * step, 6) for c in (*combo, last)))
    return grid


def build_pairs(
    matcher: Matcher,
    offers: Sequence[JobOffer],
    seekers: Sequence[JobSeekerProfile],
) -> PairData:
    """Calcule les composantes de tous les couples (profils triés par identifiant)."""
    seekers = sorted(seekers, key=lambda s: s.id)
    comps = np.zeros((len(offers), len(seekers), len(COMPONENTS)))
    prudence = np.zeros((len(offers), len(seekers)))
    for i, offer in enumerate(offers):
        offer_features = matcher.offer_features(offer)
        for j, seeker in enumerate(seekers):
            detail = compute_score(matcher.seeker_features(seeker), offer_features)
            comps[i, j] = [detail.components[name] for name in COMPONENTS]
            prudence[i, j] = (
                REQUIRED_FLOOR + (1 - REQUIRED_FLOOR) * detail.required_ratio
            )
    return PairData(
        offer_ids=[o.id for o in offers],
        seeker_ids=[s.id for s in seekers],
        components=comps,
        prudence=prudence,
    )


def score_matrix(pairs: PairData, weights: Mapping[str, float]) -> np.ndarray:
    """Scores (offres x profils) pour un jeu de poids."""
    vector = np.array([weights.get(name, 0.0) for name in COMPONENTS])
    return (pairs.components @ vector) * pairs.prudence


def _ranked_ids(row: np.ndarray, seeker_ids: Sequence[str], k: int) -> list[str]:
    order = np.lexsort((np.arange(len(row)), -row))[:k]
    return [seeker_ids[i] for i in order]


def evaluate_weights(
    pairs: PairData,
    weights: Mapping[str, float],
    offer_ids: Sequence[str],
    qrels: Qrels,
    k: int = 5,
) -> EvalResult:
    """nDCG@k et précision@k d'un jeu de poids sur des offres données."""
    scores = score_matrix(pairs, weights)
    row_of = {offer_id: i for i, offer_id in enumerate(pairs.offer_ids)}

    def rank(offer_id: str) -> list[str]:
        return _ranked_ids(scores[row_of[offer_id]], pairs.seeker_ids, k)

    return evaluate_ranker(rank, offer_ids, qrels, k)


def grid_search(
    pairs: PairData,
    offer_ids: Sequence[str],
    qrels: Qrels,
    step: float = 0.1,
    k: int = 5,
) -> list[tuple[Weights, float]]:
    """Évalue chaque jeu de poids ; retourne (poids, nDCG), du meilleur au pire."""
    results = []
    for vector in simplex_grid(step):
        weights = Weights.from_dict(dict(zip(COMPONENTS, vector, strict=True)))
        ndcg = evaluate_weights(pairs, weights.as_dict(), offer_ids, qrels, k).ndcg
        results.append((weights, ndcg))
    results.sort(key=lambda item: -item[1])
    return results


def jaccard_ranker(
    matcher: Matcher,
    offers: Mapping[str, JobOffer],
    seekers: Sequence[JobSeekerProfile],
    k: int = 5,
):
    """Référence simple : similarité de Jaccard entre compétences offre et profil."""
    skill_sets = {s.id: set(matcher.seeker_features(s).skills) for s in seekers}

    def rank(offer_id: str) -> list[str]:
        wanted = {
            r.skill for r in matcher.offer_features(offers[offer_id]).requirements
        }
        scored = []
        for seeker_id, skills in skill_sets.items():
            union = wanted | skills
            scored.append(
                (-(len(wanted & skills) / len(union) if union else 0), seeker_id)
            )
        return [seeker_id for _, seeker_id in sorted(scored)[:k]]

    return rank
