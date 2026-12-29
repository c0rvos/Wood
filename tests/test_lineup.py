"""Ready job lineup, pre-output failover and phone AI fallback keep the zero-paid and consent rules."""
from time import monotonic
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings
from backend.model_router import Generation, select
from backend.providers import keys, streaming
from backend.providers.models import ModelError, pricing

TOKEN = "lineup-test-credential-" * 2
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(keys, "CONFIG_JSON", tmp_path / "api-models.json")
    monkeypatch.setattr(keys, "get", lambda *_: "test-service")
    monkeypatch.setattr(keys, "saved", lambda *_: None)
    return Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path / "wood.db")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers=AUTH) as http:
        yield http


def test_job_preset_fails_over_only_to_free_candidates(client, settings, monkeypatch):
    settings.free_models.update({"groq/primary", "groq/backup", "groq/paid-backup"})
    settings.manual_billable_models.add("groq/paid-backup")
    seen = []

    async def fake_generate(body, _settings, _usage):
        seen.append(body.model)
        if body.model == "primary":
            raise ModelError("rate_limit")
        yield "Backup answer from " + body.model

    monkeypatch.setattr(streaming, "generate", fake_generate)
    response = client.post("/api/v1/chat/stream", json={
        "message": "Hello", "mode": "groq", "model": "primary", "strategy": "manual",
        "job_model": True,
        "candidates": [
            {"provider": "groq", "model": "paid-backup"},
            {"provider": "openrouter", "model": "z-ai/glm-5.3:free"},
            {"provider": "groq", "model": "backup"},
        ],
    })
    assert response.is_success, response.text
    assert "Backup answer from z-ai/glm-5.3:free" in response.text and '"type": "done"' in response.text
    assert "paid-backup" not in seen
    assert seen == ["primary", "z-ai/glm-5.3:free"]
    assert response.text.count('"type": "route"') == 2
    assert "Fallback · Approved free model" in response.text


def test_job_preset_primary_wins_over_capability_ranked_candidates(client, settings, monkeypatch):
    settings.free_models.update({"groq/primary", "groq/coder"})
    seen = []

    async def fake_generate(body, _settings, _usage):
        seen.append(body.model)
        yield "Preset answer"
    monkeypatch.setattr(streaming, "generate", fake_generate)
    response = client.post("/api/v1/chat/stream", json={
        "message": "Write a python function to sort items", "mode": "groq", "model": "primary",
        "strategy": "manual", "job_model": True,
        "candidates": [{"provider": "groq", "model": "coder", "priority": 0, "capabilities": ["coding"]}],
    })
    assert response.is_success and seen == ["primary"], (seen, response.text)


def test_offline_local_candidate_does_not_break_hosted_job(client, settings, monkeypatch):
    from backend import model_router
    settings.free_models.update({"groq/primary", "magnitude/local-model"})

    async def models_for(provider, _settings):
        if provider == "magnitude":
            raise ModelError("magnitude_offline", 503)
        return []

    monkeypatch.setattr(model_router, "list_models", models_for)

    async def fake_generate(body, _settings, _usage):
        yield "Primary groq answer"
    monkeypatch.setattr(streaming, "generate", fake_generate)
    response = client.post("/api/v1/chat/stream", json={
        "message": "Hello", "mode": "groq", "model": "primary", "strategy": "manual", "job_model": True,
        "candidates": [{"provider": "magnitude", "model": "local-model"}],
    })
    assert response.is_success and "Primary groq answer" in response.text and '"type": "done"' in response.text


def test_job_preset_never_uses_manual_only_for_primary(client, settings):
    settings.manual_billable_models.add("groq/paid")
    body = Generation(message="Write code", mode="groq", model="paid", strategy="manual", job_model=True)
    with pytest.raises(ModelError) as caught:
        __import__("asyncio").run(select(body, settings))
    assert caught.value.code == "free_only"


def test_analyze_pins_consented_model(client, settings, monkeypatch):
    settings.free_models.update({"gemini/gemini-2.5-flash", "groq/backup"})
    calls = []

    async def fake_inspect(_files, _question):
        return "Local file report", "Excerpt text", []

    async def fake_generate(body, _settings, _usage):
        calls.append((body.mode, body.model))
        raise ModelError("rate_limit")
        yield ""

    import importlib
    foundation_module = importlib.import_module("backend.api.foundation")
    monkeypatch.setattr(foundation_module, "inspect_files", fake_inspect)
    monkeypatch.setattr(streaming, "generate", fake_generate)
    response = client.post("/api/v1/analyze", json={
        "files": [{"name": "note.txt", "data": "aGVsbG8="}],
        "share": True,
        "request": {
            "message": "Summarize this file", "mode": "gemini", "model": "gemini-2.5-flash",
            "strategy": "manual", "job_model": True,
            "candidates": [{"provider": "groq", "model": "backup"}],
        },
    })
    assert not response.is_success
    assert calls == [("gemini", "gemini-2.5-flash")]

    offline = client.post("/api/v1/analyze", json={
        "files": [{"name": "note.txt", "data": "aGVsbG8="}],
        "share": False,
        "request": {"message": "Summarize", "mode": "local", "strategy": "manual"},
    })
    assert offline.is_success and offline.json()["label"] == "WOOD · local inspection"


@pytest.fixture
def linked(tmp_path, monkeypatch, settings):
    from backend import mobile
    monkeypatch.setattr(mobile, "addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(mobile, "private_ip", lambda host: host == "127.0.0.1")
    cfg = Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path / "mobile.db")
    cfg.free_models.update({"groq/openai/gpt-oss-120b", "groq/paid-model"})
    cfg.manual_billable_models.add("groq/paid-model")
    app = create_app(cfg, picker=lambda: None)
    links = []
    original = mobile.Mobile.start

    def start(self, host):
        original(self, host)
        links.append(self.link)

    monkeypatch.setattr(mobile.Mobile, "start", start)
    with TestClient(app, headers=AUTH) as pc:
        assert pc.post("/api/v1/mobile", json={"action": "start", "address": "127.0.0.1"}).is_success
        link = links[0]
        assert link.settings is cfg
        phone = TestClient(link, base_url="https://" + link.host, client=("127.0.0.1", 40002))
        phone.headers["authorization"] = "Bearer " + link.ticket
        start_data = phone.post("/sync", json={"action": "join"}).json()
        phone.headers["authorization"] = "Bearer " + start_data["token"]
        assert pc.post("/api/v1/mobile", json={"action": "approve", "code": start_data["code"]}).is_success
        yield pc, phone, link


def test_phone_chat_and_review_fallback_stay_free(linked, monkeypatch):
    from backend import mobile
    _, phone, link = linked

    async def offline_models(_provider, _settings):
        raise ModelError("ollama_offline", 503)

    calls = []

    async def fake_complete(body, settings):
        calls.append((body.mode, body.model))
        assert pricing(body.mode, body.model, settings) in ("free", "confirmed_free")
        return "Free AI answer for the phone."

    async def offline_local(*_args, **_kwargs):
        raise ModelError("magnitude_offline", 503)

    monkeypatch.setattr(mobile.models, "list_models", offline_models)
    monkeypatch.setattr(mobile.models, "local_task", offline_local)
    monkeypatch.setattr(mobile.models, "complete", fake_complete)

    result = phone.post("/sync", json={"action": "chat", "text": "Explain how rainbows form"}).json()
    cid = result["conversation"]
    sync = phone.post("/sync", json={"action": "sync", "conversation": cid}).json()
    turn = sync["turns"][0]
    assert turn["answer"] == "Free AI answer for the phone."
    assert turn["label"] == "groq · openai/gpt-oss-120b"
    assert calls == [("groq", "openai/gpt-oss-120b")]

    # Learned/local answers never call hosted or local engines.
    before = len(calls)
    result = phone.post("/sync", json={"action": "chat", "text": "Give me a challenge"}).json()
    sync = phone.post("/sync", json={"action": "sync", "conversation": result["conversation"]}).json()
    assert sync["turns"][0]["label"] == "WOOD · Android"
    assert len(calls) == before

    reviewed = phone.post("/sync", json={"action": "review", "text": "def first(xs): return xs[0]"})
    assert reviewed.is_success and "Free AI answer for the phone." in reviewed.json()["review"]
    assert "openai/gpt-oss-120b" in reviewed.json()["review"]
