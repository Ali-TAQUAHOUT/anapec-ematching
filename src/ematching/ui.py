"""Interface web de démonstration, servie par l'API elle-même sur /ui.

La page n'a aucun droit particulier : elle appelle les routes publiques de l'API
avec la clé saisie par l'utilisateur, qui n'est jamais enregistrée.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

PAGE = Path(__file__).resolve().parent / "static" / "index.html"


def install_ui(app: FastAPI) -> None:
    """Publie la page sur /ui (absente de la documentation OpenAPI)."""
    html = PAGE.read_text(encoding="utf-8")

    @app.get("/ui", include_in_schema=False, response_class=HTMLResponse)
    def interface() -> str:
        return html
