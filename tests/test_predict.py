"""Route /predict, métriques Prometheus et démarrage (exigences du TP intégrateur)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import READER, make_offer, make_seeker
from ematching.api import create_app
from ematching.config import ConfigError, Settings, load_model

DATASET = Path(__file__).resolve().parents[1] / "data" / "dataset"


def pair(**seeker) -> dict:
    return {"offer": make_offer(), "seeker": make_seeker(**seeker)}


def test_home(client):
    assert client.get("/").json()["docs"] == "/faux"


def test_predict_strong_and_weak(client):
    strong = client.post(
        "/predict",
        json=pair(
            skills=[{"name": n, "level": 5} for n in ("Python", "Docker", "Kubernetes")]
        ),
        headers=READER,
    ).json()
    assert strong["prediction"] == "adequation_forte"
    assert strong["score"] == pytest.approx(1.0)
    assert strong["explanation"]
    weak = client.post(
        "/predict", json=pair(skills=[{"name": "Comptabilité"}]), headers=READER
    ).json()
    assert weak["prediction"] == "adequation_faible"


def test_predict_stores_nothing(client):
    client.post("/predict", json=pair(), headers=READER)
    assert client.get("/seekers", headers=READER).json()["total"] == 0


def test_predict_rejects_bad_requests(client):
    assert client.post("/predict", json={}, headers=READER).status_code == 422
    assert client.post("/predict", json=pair()).status_code == 401
    unknown = client.post(
        "/predict", json=pair(skills=[{"name": "zzz"}]), headers=READER
    )
    assert unknown.json()["error"]["code"] == "UNKNOWN_SKILL"


def test_prometheus_metrics_are_public_and_count_predictions(seeded):
    seeded.post("/predict", json=pair(), headers=READER)
    seeded.get("/offers/O1/matches", headers=READER)
    seeded.get("/seekers/S1/matches", headers=READER)
    response = seeded.get("/metrics")
    assert response.status_code == 200
    text = response.text
    assert 'ematching_predictions_total{classe="' in text
    assert 'source="predict"} 1.0' in text
    assert 'ematching_catalog_size{type="seekers"} 3.0' in text
    assert "ematching_score_drift_psi NaN" in text
    assert "ematching_model_info{" in text
    # Séries utilisées par les requêtes PromQL du tableau de bord
    assert 'http_request_duration_seconds_bucket{handler="/predict",le="0.5"' in text
    assert 'handler="/predict",method="POST",status="2xx"' in text
    # Aucun identifiant de personne ni d'offre dans les étiquettes
    assert "S1" not in text
    assert "O1" not in text


def test_drift_is_published_when_enough_scores(tmp_path):
    reference = tmp_path / "ref.json"
    reference.write_text(json.dumps({"scores": [0.9] * 50}))
    app = create_app(
        Settings(reference_scores_path=str(reference), seed_dir=str(DATASET))
    )
    client = TestClient(app)
    for offer in ("O001", "O002"):
        client.get(f"/offers/{offer}/matches", headers=READER)
    line = next(
        ln
        for ln in client.get("/metrics").text.splitlines()
        if ln.startswith("ematching_score_drift_psi ")
    )
    assert float(line.split()[1]) > 0


def test_demo_seed_fills_only_an_empty_database(tmp_path):
    settings = Settings(db_path=str(tmp_path / "db.sqlite"), seed_dir=str(DATASET))
    first = TestClient(create_app(settings))
    assert first.get("/offers", headers=READER).json()["total"] == 40
    assert first.get("/seekers", headers=READER).json()["total"] == 300
    first.app.state.ctx.store.delete_offer("O001")
    second = TestClient(create_app(settings))
    assert second.get("/offers", headers=READER).json()["total"] == 39


def test_health_identifies_the_deployed_model(tmp_path, monkeypatch):
    path = tmp_path / "m.json"
    path.write_text(
        json.dumps(
            {
                "weights": {"coverage": 1.0},
                "threshold": 0.6,
                "source": "test",
                "mlflow_run_id": "abc123",
            }
        )
    )
    assert load_model(None).run_id == "aucun"
    monkeypatch.setenv("EMATCHING_ENV", "prod")
    monkeypatch.setenv("EMATCHING_API_KEYS", "k:reader")
    monkeypatch.setenv("EMATCHING_DB", ":memory:")
    monkeypatch.setenv("EMATCHING_WEIGHTS_FILE", str(path))
    settings = Settings.from_env()
    assert settings.threshold == 0.6
    body = TestClient(create_app(settings)).get("/health").json()
    assert body["model_run_id"] == "abc123"


def test_production_refuses_a_missing_model_file(monkeypatch):
    monkeypatch.setenv("EMATCHING_ENV", "prod")
    monkeypatch.setenv("EMATCHING_API_KEYS", "k:reader")
    monkeypatch.setenv("EMATCHING_WEIGHTS_FILE", "/absent.json")
    with pytest.raises(ConfigError, match="introuvable"):
        Settings.from_env()
