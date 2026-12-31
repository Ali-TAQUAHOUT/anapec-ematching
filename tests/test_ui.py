"""Interface de démonstration."""


def test_interface_is_served(client):
    response = client.get("/ui")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "e-matching" in response.text


def test_interface_is_not_in_the_api_documentation(client):
    assert "/ui" not in client.get("/openapi.json").json()["paths"]
