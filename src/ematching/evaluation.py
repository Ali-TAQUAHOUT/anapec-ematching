"""Mesure de la qualité du classement : nDCG@k et précision@k.

Les jugements de pertinence (« qrels ») associent à chaque offre une note de 0 à 3
pour chaque profil. Avec les données synthétiques du prototype, ces notes sont
simulées ; elles doivent être remplacées par des jugements de conseillers.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass

Qrels = Mapping[str, Mapping[str, int]]
RankFn = Callable[[str], Sequence[str]]


def dcg(gains: Sequence[int]) -> float:
    """Gain cumulé actualisé, avec gain exponentiel 2^rel - 1."""
    return sum((2**g - 1) / math.log2(i + 2) for i, g in enumerate(gains))


def ndcg_at_k(ranked: Sequence[str], judgments: Mapping[str, int], k: int) -> float:
    """nDCG@k pour un classement ; 0 si aucun profil n'est pertinent."""
    gains = [judgments.get(item, 0) for item in ranked[:k]]
    ideal = sorted(judgments.values(), reverse=True)[:k]
    best = dcg(ideal)
    return dcg(gains) / best if best > 0 else 0.0


def precision_at_k(
    ranked: Sequence[str], judgments: Mapping[str, int], k: int, threshold: int = 2
) -> float:
    """Part des k premiers dont la pertinence atteint le seuil."""
    top = ranked[:k]
    if not top:
        return 0.0
    return sum(1 for item in top if judgments.get(item, 0) >= threshold) / len(top)


@dataclass(frozen=True)
class EvalResult:
    """Moyennes sur un ensemble d'offres, et détail par offre."""

    ndcg: float
    precision: float
    per_offer: dict[str, float]


def evaluate_ranker(
    rank_fn: RankFn, offer_ids: Sequence[str], qrels: Qrels, k: int = 5
) -> EvalResult:
    """Évalue un classeur (offre -> identifiants de profils classés)."""
    per_offer: dict[str, float] = {}
    precisions: list[float] = []
    for offer_id in offer_ids:
        judgments = qrels.get(offer_id, {})
        ranked = rank_fn(offer_id)
        per_offer[offer_id] = ndcg_at_k(ranked, judgments, k)
        precisions.append(precision_at_k(ranked, judgments, k))
    count = max(len(offer_ids), 1)
    return EvalResult(
        ndcg=sum(per_offer.values()) / count,
        precision=sum(precisions) / count,
        per_offer=per_offer,
    )
