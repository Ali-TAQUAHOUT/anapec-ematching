"""Modèle MLflow « pyfunc » : empaquette les poids du score (models-from-code)."""

import json

import mlflow.pyfunc
import numpy as np
from mlflow.models import set_model

COMPONENTS = ("coverage", "level", "experience", "education", "location")


class ScorerModel(mlflow.pyfunc.PythonModel):
    """Calcule le score à partir des composantes déjà calculées d'un couple."""

    def load_context(self, context):
        """Charge les poids enregistrés avec le modèle."""
        with open(context.artifacts["weights"], encoding="utf-8") as handle:
            self.weights = json.load(handle)["weights"]

    def predict(self, context, model_input, params=None):
        """Retourne un score par ligne (composantes et required_ratio en colonnes)."""
        vector = np.array([self.weights[name] for name in COMPONENTS])
        base = model_input[list(COMPONENTS)].to_numpy() @ vector
        prudence = 0.5 + 0.5 * model_input["required_ratio"].to_numpy()
        return base * prudence


set_model(ScorerModel())
