import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings

TOKEN = "test-only-" * 4
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"test.db",
                        allowed_origins=["http://localhost:5173"])
    with TestClient(create_app(settings)) as client:
        yield client


def test_health(client):
    response = client.get("/health")
    assert response.json() == {"status": "ok", "name": "WOOD"}
    assert response.headers["X-Request-ID"]


def test_desktop_pet_off_by_default(client):
    path = "/api/v1/desktop-pet"
    assert client.get(path).status_code == 401
    assert client.post(path, json={"enabled": True}).status_code == 401
    assert client.get(path, headers=AUTH).json()["enabled"] is False
    assert client.post(path, headers=AUTH, json={"enabled": "true"}).status_code == 422
    assert client.post(path, headers=AUTH, json={"enabled": False}).json()["enabled"] is False


def test_desktop_pet_restores_local_choice(tmp_path, monkeypatch):
    from backend.desktop_pet import DesktopPet
    actions = []
    monkeypatch.setattr(DesktopPet, "enable", lambda self, enabled: actions.append(enabled))
    monkeypatch.setattr(DesktopPet, "shutdown", lambda self: actions.append("shutdown"))
    settings = Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"test.db")
    (tmp_path/"pip.enabled").touch()
    with TestClient(create_app(settings)) as client:
        assert actions == [True]
        client.post("/api/v1/desktop-pet", headers=AUTH, json={"enabled": False})
    assert actions == [True, False, "shutdown"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer wrong"}])
def test_unauthorized(client, headers):
    response = client.post("/chat", headers=headers, json={"message": "private"})
    assert response.status_code == 401
    assert response.json() == {"error": "unauthorized", "request_id": response.headers["X-Request-ID"]}


def test_mock_reply(client):
    response = client.post("/chat", headers=AUTH, json={"message": " Hello "})
    assert response.status_code == 200
    assert response.json() == {"reply": "WOOD (mock): Hello"}


@pytest.mark.parametrize("message", [" ", "x" * 8001])
def test_invalid_message(client, message):
    response = client.post("/chat", headers=AUTH, json={"message": message})
    assert response.status_code == 422
    assert response.json()["error"] == "invalid_request"


def test_origin_allowlist(client):
    for origin in ["http://localhost:5173", "https://unknown.example"]:
        response = client.options(
            "/chat", headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
        )
        assert response.headers.get("access-control-allow-origin") == (
            origin if origin == "http://localhost:5173" else None
        )
