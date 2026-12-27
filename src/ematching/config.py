"""Configuration lue dans les variables d'environnement (aucun secret dans le code)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

from .scoring import DEFAULT_WEIGHTS, Weights

MODEL_VERSION = "scorer-v1"
DEFAULT_THRESHOLD = 0.80
ROLES = frozenset({"reader", "counselor", "admin"})
_DEV_KEYS = {
    "dev-reader": "reader",
    "dev-counselor": "counselor",
    "dev-admin": "admin",
}


class ConfigError(ValueError):
    """Configuration invalide ou incomplète."""


def parse_api_keys(raw: str) -> dict[str, str]:
    """Lit « cle1:role1,cle2:role2 » et vérifie les rôles."""
    keys: dict[str, str] = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        key, _, role = item.partition(":")
        if not key or role not in ROLES:
            raise ConfigError(f"Entrée de clé API invalide (rôles : {sorted(ROLES)})")
        keys[key] = role
    return keys


@dataclass(frozen=True)
class ModelFile:
    """Modèle exporté par l'entraînement : poids, seuil de classe et traçabilité."""

    weights: Weights = DEFAULT_WEIGHTS
    threshold: float = DEFAULT_THRESHOLD
    source: str = "intégré"
    run_id: str = "aucun"


def load_model(path: str | None) -> ModelFile:
    """Lit le fichier produit par MLflow, ou retourne le modèle intégré."""
    if not path or not Path(path).is_file():
        return ModelFile()
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return ModelFile(
        weights=load_weights(path),
        threshold=float(data.get("threshold", DEFAULT_THRESHOLD)),
        source=str(data.get("source", "inconnu")),
        run_id=str(data.get("mlflow_run_id", "inconnu")),
    )


def load_weights(path: str | None) -> Weights:
    """Charge les poids (fichier produit par MLflow) ou les poids par défaut."""
    if path and Path(path).is_file():
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return Weights.from_dict(data.get("weights", data))
    return DEFAULT_WEIGHTS


@dataclass(frozen=True)
class Settings:
    """Paramètres de l'application."""

    env: str = "dev"
    db_path: str = ":memory:"
    api_keys: dict[str, str] = field(default_factory=lambda: dict(_DEV_KEYS))
    weights: Weights = DEFAULT_WEIGHTS
    model_version: str = MODEL_VERSION
    reference_scores_path: str | None = None
    threshold: float = DEFAULT_THRESHOLD
    model_source: str = "intégré"
    model_run_id: str = "aucun"
    seed_dir: str | None = None

    @classmethod
    def from_env(cls) -> Settings:
        """Construit les paramètres depuis l'environnement.

        En dehors du mode « dev », les clés API doivent être fournies explicitement.
        """
        env = os.environ.get("EMATCHING_ENV", "dev")
        raw_keys = os.environ.get("EMATCHING_API_KEYS", "")
        if raw_keys:
            keys = parse_api_keys(raw_keys)
        elif env == "dev":
            keys = dict(_DEV_KEYS)
        else:
            raise ConfigError("EMATCHING_API_KEYS est obligatoire hors mode dev")
        model_path = os.environ.get("EMATCHING_WEIGHTS_FILE")
        if env != "dev" and model_path and not Path(model_path).is_file():
            # Ne jamais servir en silence un autre modèle que celui validé
            raise ConfigError(f"Fichier de modèle introuvable : {model_path}")
        model = load_model(model_path)
        return cls(
            env=env,
            db_path=os.environ.get("EMATCHING_DB", "var/ematching.db"),
            api_keys=keys,
            weights=model.weights,
            threshold=model.threshold,
            model_source=model.source,
            model_run_id=model.run_id,
            seed_dir=os.environ.get("EMATCHING_SEED_DIR"),
            reference_scores_path=os.environ.get("EMATCHING_REFERENCE_SCORES"),
        )
