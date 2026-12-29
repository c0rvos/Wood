"""WOOD Local: private example learning from API/Ollama chats, recall, corrections and erasure."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.cloud import ROUTES
from backend.config import Settings
from backend.database.sqlite import SQLite
from backend import model_router
from backend.providers import keys, streaming

TOKEN = "wood-local-test-credential-123456"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(keys, "CONFIG_JSON", tmp_path / "api-models.json")
    monkeypatch.setattr(keys, "get", lambda *_: "test-key")
    monkeypatch.setattr(keys, "saved", lambda *_: None)
    async def installed(*_):
        return ["local-test"]
    monkeypatch.setattr(model_router, "list_models", installed)
    return Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path / "wood.db",
                    free_models={"groq/test-free"})


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers=AUTH) as http:
        yield http


def ask(client, message, *, mode="local", extra=None):
    body = {"message": message, "mode": mode, "strategy": "manual",
            "model": None if mode == "local" else ("local-test" if mode == "ollama" else "test-free")}
    body.update(extra or {})
    response = client.post("/api/v1/chat", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def save_exchange(client, question, answer, provider="ollama", learn=True, cid=None):
    cid = cid or str(uuid4())
    turn = {"turn_id": str(uuid4()), "question": question, "answer": answer,
            "provider": provider, "label": "Test model"}
    res = client.post(f"/api/v1/conversations/{cid}/messages",
                      json={"expected": 0, "turns": [turn], "learn": learn})
    return cid, res


def test_wood_learns_from_ollama_and_api_and_recalls_offline(client, monkeypatch):
    seen = []

    async def fake_generate(body, settings, usage):
        seen.append(body)
        usage.input_tokens, usage.output_tokens = 10, 5
        yield "Use a virtual environment and pip to install dependencies cleanly."

    monkeypatch.setattr(streaming, "generate", fake_generate)
    res = ask(client, "How do I set up Python packages in a virtual environment?", mode="ollama")
    assert "virtual environment" in res["reply"]
    cid, saved = save_exchange(client, "How do I set up Python packages in a virtual environment?",
                               res["reply"], provider="ollama")
    assert saved.status_code == 200
    cid2, saved2 = save_exchange(client, "Which tea helps with sleep?",
                                 "Chamomile tea is commonly chosen for a calming evening routine.", provider="groq")
    assert saved2.status_code == 200

    # Offline WOOD answers similar questions without calling a provider.
    seen.clear()
    recalled = ask(client, "How can I set up python packages in a virtual environment?")
    assert recalled["selection"]["provider"] == "local"
    assert recalled["selection"]["model"] == "WOOD"
    assert "virtual environment" in recalled["reply"]
    assert "ollama" in recalled["reply"]
    tea = ask(client, "What tea helps with sleep?")
    assert "Chamomile" in tea["reply"]
    assert seen == []

    lessons = client.get("/api/v1/wood", params={"query": "virtual"}).json()
    assert lessons["count"] == 1
    assert lessons["items"][0]["provider"] == "ollama"
    assert cid and cid2


def test_existing_history_backfills_once_and_respects_deletion(settings, client):
    # Simulate a message persisted before WOOD Local existed (no opt-out marker).
    with SQLite(settings.sqlite_path).connect() as db:
        db.execute("insert into conversations values('old-chat','Old',1,'2026-01-01T00:00:00+00:00')")
        db.execute("insert into messages values(?,?,?,?,?,?,?)",
                   ("old-chat", 1, "t1", "How do I restart the print spooler service?",
                    "Open Services, find Print Spooler and choose Restart.", "ollama", "old"))
    first = ask(client, "How can I restart the print spooler?")
    assert "Print Spooler" in first["reply"]
    lesson = client.get("/api/v1/wood").json()["items"][0]
    assert client.delete(f"/api/v1/wood/{lesson['id']}").json() == {"deleted": True}
    assert "haven’t learned" in ask(client, "How can I restart the print spooler?")["reply"]


def test_owner_correction_overrides_model_example_and_survives_clear(client):
    save_exchange(client, "What port does WOOD use?", "WOOD uses port 3000.", provider="ollama")
    taught = client.post("/api/v1/wood", json={
        "question": "What port does WOOD use?",
        "answer": "WOOD uses local port 17483 on desktop."})
    assert taught.status_code == 200
    answer = ask(client, "Which port is WOOD running on?")["reply"]
    assert answer == "WOOD uses local port 17483 on desktop."

    items = client.get("/api/v1/wood").json()["items"]
    owner_item = next(i for i in items if i["provider"] == "owner")
    assert client.post("/api/v1/wood", json={
        "id": owner_item["id"], "question": "What port does WOOD use?",
        "answer": "Desktop WOOD listens on 127.0.0.1 port 17483."}).status_code == 200
    assert ask(client, "What port does WOOD use?")["reply"] == "Desktop WOOD listens on 127.0.0.1 port 17483."

    assert client.delete("/api/v1/wood").status_code == 200
    remaining = client.get("/api/v1/wood").json()["items"]
    assert [i["provider"] for i in remaining] == ["owner"]
    assert "haven’t learned" not in ask(client, "What port does WOOD use?")["reply"]


def test_privacy_filters_pause_and_local_echo_never_learn(client):
    _, rejected = save_exchange(
        client, "My api key is sk-1234567890abcdefghijklmno", "A harmless answer about settings.")
    assert rejected.status_code in (400, 403, 422)
    assert save_exchange(client, "My password is hunter2hunter2", "Sure")[1].status_code in (400, 403, 422)
    for bad in ("Email me at sam@example.com for the itinerary details",
                "My seed phrase backup location", "Please do not remember my street",
                "Off the record, where is my notebook"):
        cid, res = save_exchange(client, bad, "A harmless sounding answer about daily configuration steps.", provider="ollama")
        assert res.status_code == 200, bad

    for provider, learn in (("local", True), ("mock", True), ("ollama", False)):
        _, res = save_exchange(client, "Best coastal trails near Casablanca", "Try the coastal paths.",
                               provider=provider, learn=learn)
        assert res.status_code == 200
    assert client.get("/api/v1/wood").json()["count"] == 0

    assert client.patch("/api/v1/memories", json={"learning": False}).json()["learning"] is False
    _, res = save_exchange(client, "Best time to water basil plants", "Morning watering reduces evaporation.", provider="ollama")
    assert res.status_code == 200
    assert client.get("/api/v1/wood").json()["count"] == 0
    # Explicit owner teaching still works while automatic learning is paused.
    assert client.post("/api/v1/wood", json={
        "question": "Best time to water basil plants", "answer": "Water basil early in the morning."}).status_code == 200
    assert ask(client, "When should I water basil plants?")["reply"] == "Water basil early in the morning."


def test_conversation_deletion_cascades_to_examples_and_index(settings, client):
    cid, res = save_exchange(client, "How do I fold a paper crane?",
                             "Fold a square sheet into a preliminary base, then shape the wings.", provider="groq")
    assert res.status_code == 200
    assert "preliminary base" in ask(client, "How can I fold a paper crane?")["reply"]
    assert client.delete(f"/api/v1/conversations/{cid}?revision=1").status_code == 200
    assert client.get("/api/v1/wood").json()["count"] == 0
    with SQLite(settings.sqlite_path).connect() as db:
        assert db.execute("select count(*) from wood_terms").fetchone()[0] == 0
    assert "haven’t learned" in ask(client, "How can I fold a paper crane?")["reply"]


def test_personal_facts_and_legacy_chat_and_auth(settings, client):
    companion = client.post("/api/v1/companion", json={"message": "My name is Ada. I am building Atlas."}).json()
    assert companion["learned"] is True
    assert "Atlas" in ask(client, "What am I building?")["reply"]
    assert "Ada" in ask(client, "What is my name?")["reply"]

    legacy = client.post("/chat", json={"message": "Who are you?", "mode": "local"})
    assert legacy.status_code == 200 and "WOOD" in legacy.json()["reply"]

    unauth = TestClient(client.app)
    assert unauth.get("/api/v1/wood").status_code in (401, 403)
    # Local learning routes are excluded from the hosted HTTPS gateway.
    assert not ROUTES.fullmatch("/api/v1/wood")
    assert not ROUTES.fullmatch("/api/v1/wood/123")
