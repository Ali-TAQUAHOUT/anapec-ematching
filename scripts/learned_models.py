"""Modèles appris sur les jugements de pertinence (scikit-learn).

Question posée au classifieur : ce profil est-il pertinent pour cette offre
(jugement >= 2) ? Les variables sont les cinq composantes du score, multipliées
par le facteur de prudence.

- LogisticRegression : ses coefficients positifs, normalisés, SONT des poids du
  score. Le modèle appris est donc déployable sans perdre l'explicabilité.
- RandomForest : sert de point de comparaison. Il n'est pas déployable ici, car
  l'API doit pouvoir expliquer chaque score composante par composante.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

from ematching.evaluation import EvalResult, Qrels, evaluate_ranker
from ematching.scoring import COMPONENTS
from ematching.tuning import PairData

RELEVANT = 2  # note de pertinence (0 à 3) à partir de laquelle un profil convient


def features(pairs: PairData) -> np.ndarray:
    """Variables (offres x profils x composantes), prudence incluse."""
    return pairs.components * pairs.prudence[..., None]


def judged(
    pairs: PairData, values: np.ndarray, offer_ids: Sequence[str], qrels: Qrels
) -> tuple[np.ndarray, np.ndarray]:
    """Valeurs et étiquettes binaires des couples jugés pour ces offres."""
    rows = {o: i for i, o in enumerate(pairs.offer_ids)}
    cols = {s: i for i, s in enumerate(pairs.seeker_ids)}
    x, y = [], []
    for offer_id in offer_ids:
        for seeker_id, note in qrels[offer_id].items():
            x.append(values[rows[offer_id], cols[seeker_id]])
            y.append(int(note >= RELEVANT))
    return np.array(x), np.array(y)


def best_threshold(scores: np.ndarray, labels: np.ndarray) -> float:
    """Seuil de classe qui maximise le F1 macro (à choisir sur l'entraînement)."""
    grid = np.round(np.arange(0.20, 0.96, 0.01), 2)
    f1 = [f1_score(labels, scores >= t, average="macro") for t in grid]
    return float(grid[int(np.argmax(f1))])


def classification_metrics(predicted: np.ndarray, labels: np.ndarray) -> dict:
    """Accuracy et F1 macro, comme dans le TP."""
    return {
        "accuracy": float(accuracy_score(labels, predicted)),
        "f1_macro": float(f1_score(labels, predicted, average="macro")),
    }


def train_logistic(x: np.ndarray, y: np.ndarray, c: float) -> LogisticRegression:
    """Régression logistique, classes rééquilibrées."""
    return LogisticRegression(C=c, max_iter=1000, class_weight="balanced").fit(x, y)


def logistic_weights(model: LogisticRegression) -> dict[str, float]:
    """Coefficients négatifs mis à zéro, puis normalisés pour sommer à 1."""
    coefs = np.clip(model.coef_[0], 0, None)
    if coefs.sum() == 0:
        raise ValueError("Aucun coefficient positif : modèle inexploitable")
    values = coefs / coefs.sum()
    return {name: float(v) for name, v in zip(COMPONENTS, values, strict=True)}


def train_forest(x: np.ndarray, y: np.ndarray, trees: int) -> RandomForestClassifier:
    """Forêt aléatoire de comparaison."""
    return RandomForestClassifier(
        n_estimators=trees,
        min_samples_leaf=5,
        max_features="sqrt",
        class_weight="balanced",
        random_state=42,
    ).fit(x, y)


def rank_by_probability(
    model: RandomForestClassifier,
    pairs: PairData,
    offer_ids: Sequence[str],
    qrels: Qrels,
    k: int,
) -> EvalResult:
    """Qualité du classement obtenu en triant par probabilité prédite."""
    x = features(pairs)
    proba = model.predict_proba(x.reshape(-1, x.shape[-1]))[:, 1].reshape(x.shape[:2])
    rows = {o: i for i, o in enumerate(pairs.offer_ids)}

    def rank(offer_id: str) -> list[str]:
        order = np.argsort(-proba[rows[offer_id]], kind="stable")[:k]
        return [pairs.seeker_ids[i] for i in order]

    return evaluate_ranker(rank, offer_ids, qrels, k)
