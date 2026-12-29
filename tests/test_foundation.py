"""Offline API checks: simulated model transports and Supabase Auth, real temporary SQLite."""
import asyncio
import json
from uuid import uuid4

import pytest
import httpx
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.api.foundation import stream
from backend.auth.sessions import Sessions
from backend.config import Settings
from backend.database.sqlite import SQLite
from backend.model_router import Generation
from backend import model_router
from backend.providers import keys, streaming
from backend.providers.models import ModelError

TOKEN = "test-credential-" * 3
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setattr(keys, "CONFIG_JSON", tmp_path / "api-models.json")
    monkeypatch.setattr(keys, "get", lambda *_: "test-service")
    monkeypatch.setattr(keys, "saved", lambda *_: None)
    async def installed(*_):
        return ["local-test"]
    monkeypatch.setattr(model_router, "list_models", installed)
    return Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"wood.db")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers=AUTH) as http:
        yield http


def test_history_survives_restart(settings, client):
    url = "/api/v1/conversations/" + str(uuid4())
    turn = dict(turn_id=str(uuid4()),question="First",answer="Hi",provider="local",label="Tools")
    batch = {"expected":0, "turns":[turn]}
    assert client.post(url+"/messages",json=batch).json() == {"revision":1}
    assert client.post(url+"/messages",json=batch).json() == {"revision":1}
    turn["answer"] = "conflicting"
    assert client.post(url+"/messages",json=batch).status_code == 409
    with TestClient(create_app(settings),headers=AUTH) as restarted:
        assert restarted.get(url+"/messages").json()[0]["answer"] == "Hi"
        assert restarted.delete(url+"?revision=2").status_code == 409
        assert restarted.delete(url+"?revision=1").status_code == 200
        assert restarted.get(url+"/messages").json() == []


def test_profile_schema(client):
    profile = {"name":"A", "language":"French","style":"balanced","instructions":"Be brief"}
    assert client.patch("/api/v1/settings",json={**profile, "user_id":"someone"}).status_code == 422
    assert client.patch("/api/v1/settings",json=profile).status_code == 200
    assert client.get("/api/v1/settings").json()["profile"] == profile


def test_session_bound_to_configured_owner(settings,monkeypatch):
    owner = uuid4()
    settings = settings.model_copy(update={"supabase_url":"https://test.supabase.co","supabase_owner_id":owner})
    async def login(self,route,*,access="",body=None):
        if route.startswith("token"):
            return {"access_token":"private-value","refresh_token":"refresh-value","expires_in":3600}
        if route=="user":
            return {"id":str(identity)}
        return {}
    monkeypatch.setattr(Sessions,"_auth",login)
    with TestClient(create_app(settings), headers=AUTH) as http:
        identity = uuid4()
        data = {"email":"someone@example.org","password":"never-return"}
        assert http.get("/api/v1/conversations").status_code == 401
        assert http.get("/capabilities").status_code == 401
        assert http.post("/api/v1/auth/sign-in",json=data).status_code == 401
        identity = owner
        login_result = http.post("/api/v1/auth/sign-in",json=data)
        assert login_result.status_code == 200
        assert "private-value" not in login_result.text + str(login_result.headers)
        assert "HttpOnly" in login_result.headers["set-cookie"]
        assert http.get("/api/v1/providers").status_code == 200
        http.post("/api/v1/auth/sign-out")
        assert http.get("/api/v1/providers").status_code == 401


def test_policy_before_network(client):
    paid = dict(message="Question",mode="openai",model="sample")
    for endpoint in ("/chat","/api/v1/chat","/api/v1/routing/preview"):
        assert client.post(endpoint,json=paid).json()["error"] == "free_only"
    hosted = dict(message="Question",mode="openrouter",model="openrouter/free")
    for extra in (dict(local_only=True),dict(message="api_key=example")):
        assert client.post("/api/v1/routing/preview",json={**hosted,**extra}).json()["error"] == "private_only"


def test_auto_approved_fallback_no_context_leak(client,monkeypatch):
    seen = []
    async def generate(body,settings,usage):
        seen.append(body)
        if body.mode == "ollama":
            raise ModelError("ollama_offline")
        usage.input_tokens=12
        usage.output_tokens=2
        yield "Hello "
        yield "world!"
    monkeypatch.setattr(streaming,"generate",generate)
    body = {"message":"Hello","strategy":"auto","memory_for":["ollama"],"memories":["local note"],
            "history":[{"provider":"ollama","question":"Local only","answer":"Private"}],
            "candidates":[{"provider":"openrouter","model":"openrouter/free"}]}
    res = client.post("/api/v1/chat/stream",json=body)
    events = [json.loads(line[6:]) for line in res.text.splitlines() if line]
    assert [e["type"] for e in events] == ["route","route","delta","delta","done"]
    assert [b.mode for b in seen]==["ollama","openrouter"]
    assert seen[0].memories and seen[0].history
    assert not seen[1].history and not seen[1].memories
    records = client.get("/api/v1/usage").json()
    assert records[0]["input_tokens"]==12 and records[1]["status"]=="ollama_offline"
    assert "Local only" not in str(records)


def test_no_failover_after_first_output(client,monkeypatch):
    async def partial(*_):
        yield "partial"
        raise ModelError("rate_limit")
    monkeypatch.setattr(streaming,"generate",partial)
    response = client.post("/api/v1/chat/stream",json={"message":"Hello","strategy":"auto",
        "candidates":[{"provider":"openrouter","model":"openrouter/free"}]})
    assert response.text.count('"type": "route"')==1
    assert "rate_limit" in response.text and "done" not in response.text


def test_stop_stream(settings,monkeypatch):
    async def answer(*_):
        yield "one"
        yield "two"
    monkeypatch.setattr(streaming,"generate",answer)
    store=SQLite(settings.sqlite_path)
    async def run():
        gen=stream(Generation(message="Hi",strategy="auto"),settings,store)
        assert "route" in await anext(gen)
        assert "one" in await anext(gen)
        await gen.aclose()
    asyncio.run(run())
    assert store.usage()[0]["status"] == "cancelled"


@pytest.mark.parametrize("mode",["ollama","openrouter"])
def test_stream_wire_formats(client, monkeypatch, mode):
    """Exercise the real decoders against local fixtures, with no external network."""
    original = httpx.AsyncClient
    def respond(request):
        if request.url.path=="/api/tags":
            return httpx.Response(200,json={"models":[{"name":"local-test"}]})
        assert json.loads(request.content)["stream"] is True
        if mode=="ollama":
            return httpx.Response(200,text='{"message":{"content":"Hi"}}\n'
                                  '{"done":true,"eval_count":1,"prompt_eval_count":9}\n')
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"Hi"}}]}\n\n'
                              'data: {"choices":[],"usage":{"prompt_tokens":9,"completion_tokens":1}}\n\n'
                              'data: [DONE]\n\n')
    monkeypatch.setattr(httpx,"AsyncClient",lambda **kwargs:original(transport=httpx.MockTransport(respond),**kwargs))
    response=client.post("/api/v1/chat",json={"message":"hello","mode":mode,
        "model":"local-test" if mode=="ollama" else "openrouter/free"})
    assert response.json()["reply"]=="Hi"
    assert client.get("/api/v1/usage").json()[0]["input_tokens"]==9


def test_no_credential_retention(client):
    turn=dict(turn_id=str(uuid4()),question="API_KEY=example-secret",answer="ok",provider="local",label="Tools")
    response=client.post(f"/api/v1/conversations/{uuid4()}/messages",json={"expected":0,"turns":[turn]})
    assert response.json()["error"]=="secret_detected"
    assert client.get("/api/v1/conversations").json()==[]
