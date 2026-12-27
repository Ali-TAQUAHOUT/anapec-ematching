import json

import pytest

from conftest import ADMIN, COUNSELOR, READER, make_offer, make_seeker


def test_health_is_public(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["taxonomy_version"] == "2026.11.1"


def test_security_headers_and_request_id(client):
    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Request-Id"]


@pytest.mark.parametrize(
    ("headers", "status"), [({}, 401), ({"X-API-Key": "faux"}, 401)]
)
def test_authentication_is_required(client, headers, status):
    response = client.get("/offers", headers=headers)
    assert response.status_code == status
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_reader_cannot_write(client):
    response = client.post("/offers", json=make_offer(), headers=READER)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_offer_lifecycle(client):
    created = client.post("/offers", json=make_offer(), headers=COUNSELOR)
    assert created.status_code == 201
    assert created.json()["created"] is True
    again = client.post(
        "/offers", json=make_offer(title="Autre titre"), headers=COUNSELOR
    )
    assert again.status_code == 200
    assert again.json()["created"] is False
    assert client.get("/offers/O1", headers=READER).json()["title"] == "Autre titre"
    assert client.get("/offers", headers=READER).json()["total"] == 1
    assert client.delete("/offers/O1", headers=COUNSELOR).status_code == 204
    missing = client.get("/offers/O1", headers=READER)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "OFFER_NOT_FOUND"
    assert client.delete("/offers/O1", headers=COUNSELOR).status_code == 404


def test_skills_are_stored_as_canonical_labels(client):
    client.post("/seekers", json=make_seeker(), headers=COUNSELOR)
    names = [
        s["name"] for s in client.get("/seekers/S1", headers=READER).json()["skills"]
    ]
    assert names == ["Python", "Docker"]


def test_unknown_skill_is_rejected_with_suggestions(client):
    bad = make_seeker(skills=[{"name": "Pyhton"}])
    response = client.post("/seekers", json=bad, headers=COUNSELOR)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "UNKNOWN_SKILL"
    assert "Python" in error["details"]["suggestions"]
    bad_offer = make_offer(requirements=[{"skill": "zzz"}])
    assert client.post("/offers", json=bad_offer, headers=COUNSELOR).status_code == 422


def test_validation_errors_use_the_common_format(client):
    response = client.post("/seekers", json={"id": "bad id!"}, headers=COUNSELOR)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_sensitive_fields_are_refused(client):
    response = client.post(
        "/seekers", json={**make_seeker(), "age": 30}, headers=COUNSELOR
    )
    assert response.status_code == 422


def test_matches_for_offer_are_ranked_and_explained(seeded):
    body = seeded.get("/offers/O1/matches?k=3", headers=READER).json()
    ids = [r["seeker_id"] for r in body["results"]]
    assert ids[0] == "S1"
    assert ids[-1] == "S3"
    assert body["results"][0]["explanation"]
    assert "décisionnaire" in body["disclaimer"]


def test_matches_for_seeker(seeded):
    seeded.post(
        "/offers",
        json=make_offer("O2", requirements=[{"skill": "Comptabilité"}]),
        headers=COUNSELOR,
    )
    body = seeded.get("/seekers/S1/matches", headers=READER).json()
    assert [r["offer_id"] for r in body["results"]][0] == "O1"


@pytest.mark.parametrize("path", ["/offers/ZZ/matches", "/seekers/ZZ/matches"])
def test_matches_unknown_ids(seeded, path):
    assert seeded.get(path, headers=READER).status_code == 404


def test_k_is_bounded(seeded):
    assert seeded.get("/offers/O1/matches?k=0", headers=READER).status_code == 422
    assert seeded.get("/offers/O1/matches?k=101", headers=READER).status_code == 422


def test_only_counselors_decide(seeded):
    body = {"seeker_id": "S1", "offer_id": "O1", "decision": "retenu"}
    assert seeded.post("/decisions", json=body, headers=ADMIN).status_code == 403
    assert seeded.post("/decisions", json=body, headers=READER).status_code == 403
    assert seeded.post("/decisions", json=body, headers=COUNSELOR).status_code == 201
    listed = seeded.get("/offers/O1/decisions", headers=READER).json()["items"]
    assert listed[0]["decision"] == "retenu"
    assert listed[0]["actor"].startswith("key-")


def test_rejection_needs_a_reason(seeded):
    body = {"seeker_id": "S2", "offer_id": "O1", "decision": "ecarte", "reason": " "}
    response = seeded.post("/decisions", json=body, headers=COUNSELOR)
    assert response.json()["error"]["code"] == "REASON_REQUIRED"
    body["reason"] = "Niveau insuffisant"
    assert seeded.post("/decisions", json=body, headers=COUNSELOR).status_code == 201


def test_decision_on_unknown_ids(seeded):
    body = {"seeker_id": "S1", "offer_id": "ZZ", "decision": "retenu"}
    assert seeded.post("/decisions", json=body, headers=COUNSELOR).status_code == 404
    body = {"seeker_id": "ZZ", "offer_id": "O1", "decision": "retenu"}
    assert seeded.post("/decisions", json=body, headers=COUNSELOR).status_code == 404


def test_erasure_removes_the_profile_and_is_audited(seeded):
    assert seeded.delete("/seekers/S2", headers=COUNSELOR).status_code == 204
    assert seeded.get("/seekers/S2", headers=READER).status_code == 404
    assert seeded.delete("/seekers/S2", headers=COUNSELOR).status_code == 404
    actions = [
        e["action"] for e in seeded.get("/events", headers=ADMIN).json()["items"]
    ]
    assert "seekers.erase" in actions
    ids = [
        r["seeker_id"]
        for r in seeded.get("/offers/O1/matches", headers=READER).json()["results"]
    ]
    assert "S2" not in ids


def test_bulk_import_isolates_errors_and_is_idempotent(client):
    payload = {
        "seekers": [
            make_seeker("S1"),
            make_seeker("S2", skills=[{"name": "zzz"}]),
            {"id": "S3"},
        ],
        "offers": [make_offer("O1")],
    }
    first = client.post("/integration/import", json=payload, headers=COUNSELOR).json()
    assert first["seekers"]["created"] == 1
    codes = {r["id"]: r["code"] for r in first["seekers"]["rejected"]}
    assert codes == {"S2": "UNKNOWN_SKILL", "S3": "VALIDATION_ERROR"}
    second = client.post("/integration/import", json=payload, headers=COUNSELOR).json()
    assert second["seekers"]["updated"] == 1
    assert second["offers"]["updated"] == 1


def test_list_seekers_is_paginated(seeded):
    page = seeded.get("/seekers?limit=2&offset=1", headers=READER).json()
    assert page["total"] == 3
    assert [s["id"] for s in page["items"]] == ["S2", "S3"]


def test_summary_is_admin_only(seeded):
    seeded.get("/offers/O1/matches", headers=READER)
    assert seeded.get("/monitoring/summary", headers=COUNSELOR).status_code == 403
    body = seeded.get("/monitoring/summary", headers=ADMIN).json()
    assert body["counts"] == {"seekers": 3, "offers": 1, "decisions": 0}
    route = body["routes"]["GET /offers/{offer_id}/matches"]
    assert route["count"] == 1
    assert route["p95_ms"] >= 0


def test_drift_without_reference_is_reported(seeded):
    body = seeded.get("/monitoring/drift", headers=ADMIN).json()
    assert body["status"] == "insufficient_data"


def test_drift_with_reference(tmp_path):
    from fastapi.testclient import TestClient

    from ematching.api import create_app
    from ematching.config import Settings

    reference = tmp_path / "ref.json"
    reference.write_text(json.dumps({"scores": [0.9] * 50}))
    app = create_app(Settings(reference_scores_path=str(reference)))
    client = TestClient(app)
    client.post("/offers", json=make_offer(), headers=COUNSELOR)
    for i in range(25):
        client.post(
            "/seekers",
            json=make_seeker(f"S{i}", skills=[{"name": "Docker"}]),
            headers=COUNSELOR,
        )
    for _ in range(3):  # 3 appels x 10 scores servis = 30 scores
        client.get("/offers/O1/matches?k=25", headers=READER)
    body = client.get("/monitoring/drift", headers=ADMIN).json()
    assert body["status"] == "alert"
    assert body["psi"] > 0.25
