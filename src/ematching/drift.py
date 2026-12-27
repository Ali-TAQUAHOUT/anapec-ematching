"""Dérive des scores servis par rapport à la distribution de référence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .context import AppContext
from .monitoring import drift_status, psi

MIN_SCORES = 20


def load_reference(path: str | None) -> list[float] | None:
    """Scores de référence exportés par la chaîne d'entraînement."""
    if not path or not Path(path).is_file():
        return None
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return [float(v) for v in data["scores"]]


def current_drift(ctx: AppContext, window: int = 200) -> dict[str, Any]:
    """Compare les scores servis récemment à la distribution de référence."""
    reference = load_reference(ctx.settings.reference_scores_path)
    current = ctx.store.recent_scores(window)
    if reference is None or len(current) < MIN_SCORES:
        return {"status": "insufficient_data", "served": len(current)}
    value = psi(reference, current)
    return {
        "status": drift_status(value),
        "psi": round(value, 4),
        "served": len(current),
    }
