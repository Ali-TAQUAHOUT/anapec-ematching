"""Fixtures communes : application en mémoire, en-têtes d'authentification, exemples."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ematching.api import create_app
from ematching.config import Settings

READER = {"X-API-Key": "dev-reader"}
COUNSELOR = {"X-API-Key": "dev-counselor"}
ADMIN = {"X-API-Key": "dev-admin"}


def make_seeker(seeker_id: str = "S1", **overrides) -> dict:
    """Profil valide minimal."""
    data = {
        "id": seeker_id,
        "metier": "Développeur web",
        "skills": [{"name": "Python", "level": 4}, {"name": "docker", "level": 3}],
        "experience_years": 3,
        "education_level": 3,
        "region": "Casablanca-Settat",
        "mobile": False,
    }
    return {**data, **overrides}


def make_offer(offer_id: str = "O1", **overrides) -> dict:
    """Offre valide minimale."""
    data = {
        "id": offer_id,
        "title": "Développeur Python",
        "metier": "Développeur web",
        "requirements": [
            {"skill": "Python", "min_level": 3, "weight": 5, "required": True},
            {"skill": "Docker", "min_level": 2, "weight": 3, "required": False},
            {"skill": "Kubernetes", "min_level": 2, "weight": 2, "required": False},
        ],
        "min_experience_years": 2,
        "min_education_level": 3,
        "region": "Casablanca-Settat",
        "remote_ok": False,
    }
    return {**data, **overrides}


@pytest.fixture
def client():
    """Client de test branché sur une base SQLite en mémoire."""
    app = create_app(Settings(db_path=":memory:"))
    yield TestClient(app)
    app.state.ctx.store.close()


@pytest.fixture
def seeded(client: TestClient) -> TestClient:
    """Client avec une offre et trois profils de qualité décroissante."""
    client.post("/offers", json=make_offer(), headers=COUNSELOR)
    client.post("/seekers", json=make_seeker("S1"), headers=COUNSELOR)
    weak = make_seeker(
        "S2",
        skills=[{"name": "Python", "level": 1}],
        experience_years=0,
        region="Fès-Meknès",
    )
    client.post("/seekers", json=weak, headers=COUNSELOR)
    none = make_seeker("S3", skills=[{"name": "Comptabilité", "level": 5}])
    client.post("/seekers", json=none, headers=COUNSELOR)
    return client
