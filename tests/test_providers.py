import json
from typing import get_args

import httpx
from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.config import Settings
from backend.providers import keys, models


@pytest.fixture
def client(monkeypatch, tmp_path):
    token = "test-only-" * 4
    monkeypatch.setattr(keys, "CONFIG_JSON", tmp_path / "api-models.json")
    # Keep API tests isolated from the real Windows credential store.
    monkeypatch.setattr(keys, "win32cred", None)
    settings = Settings(_env_file=None, api_token=token, sqlite_path=tmp_path / "test.db", groq_api_key="fake-groq-key",
                        manual_billable_models={p+"/sample:free" for p in models.ENDPOINTS},
                        custom_base_url="https://test.invalid/v1", cloudflare_account_id="a"*32)
    with TestClient(create_app(settings), headers={"Authorization": f"Bearer {token}"}) as client:
        yield client


class CredentialMissing(Exception):
    def __init__(self):
        super().__init__(1168)


class FakeWindowsCredentials:
    CRED_TYPE_GENERIC = 1

    def __init__(self):
        self.values = {}
        self.fail_writes = False
        self.corrupt_writes = False
        self.fail_deletes = False

    def CredWrite(self, target, blob, credential_type):
        assert credential_type == self.CRED_TYPE_GENERIC
        if self.fail_writes:
            raise RuntimeError("credential write unavailable")
        self.values[target] = b"wrong-value" if self.corrupt_writes else blob

    def CredRead(self, target, credential_type):
        assert credential_type == self.CRED_TYPE_GENERIC
        try:
            return {"CredentialBlob": self.values[target]}
        except KeyError:
            raise CredentialMissing from None

    def CredDelete(self, target, credential_type):
        assert credential_type == self.CRED_TYPE_GENERIC
        if self.fail_deletes:
            raise RuntimeError("credential delete unavailable")
        del self.values[target]


def test_windows_json_and_model_listing(client, monkeypatch):
    original = {"providers": {"gemini": {"api_key": "fake-original", "model": "flash"}}}
    keys.CONFIG_JSON.write_text(json.dumps(original), encoding="utf-8-sig")
    response = client.get("/api/v1/providers")
    assert response.json()["keys"]["gemini"] == "json"
    assert response.json()["models"]["gemini"] == "flash"
    assert "fake-original" not in response.text

    async def request(url, *, key):
        assert key == "fake-original"
        return {"data": [{"id": "models/flash"}]}

    monkeypatch.setattr(models, "request", request)
    assert client.post("/api/v1/models", json={"provider": "gemini"}).json()["models"] == ["flash"]
    blocked = client.post("/api/v1/routing/preview", json={"mode": "gemini", "model": "flash", "message": "hi"})
    assert blocked.json()["error"] == "free_only"


def test_settings_without_vault(client, monkeypatch):
    monkeypatch.setattr(keys, "win32cred", None)
    route = "/api/v1/providers/credentials"
    for key in ("fake-first", "fake-replacement"):
        result = client.post(route, json={"provider": "groq", "key": key})
        assert result.json()["keys"]["groq"] == "json"
        assert key not in result.text
        assert keys.read_config()["providers"]["groq"]["api_key"] == key
    result = client.patch("/api/v1/providers", json={"models": {"ollama": "tiny:local", "groq": "sample:free"}})
    assert "fake-replacement" not in result.text
    assert result.json()["models"]["ollama"] == "tiny:local"
    assert keys.read_config()["providers"]["groq"]["api_key"] == "fake-replacement"
    removed = client.post(route, json={"provider": "groq", "key": None})
    assert removed.json()["keys"]["groq"] == "env"
    assert keys.read_config()["providers"]["groq"] == {"api_key": "", "model": "sample:free"}


def test_local_override_does_not_delete_windows_credential(client, monkeypatch):
    monkeypatch.setattr(keys, "saved", lambda _: "fake-windows")
    result = client.post("/keys", json={"provider": "groq", "key": "fake-local"})
    assert result.json()["keys"]["groq"] == "json"
    assert client.post("/keys", json={"provider": "groq", "key": None}).json()["keys"]["groq"] == "windows"


@pytest.mark.parametrize("body", ['{"providers":', '{"providers":[]}', '{"providers":{"gemini":{"api_key":5}}}'])
def test_damaged_file_is_preserved(client, body):
    keys.CONFIG_JSON.write_text(body)
    response = client.post("/keys", json={"provider": "gemini", "key": "fake-replacement"})
    assert response.status_code == 503 and response.json()["error"] == "invalid_provider_config"
    assert "fake-replacement" not in response.text
    assert keys.CONFIG_JSON.read_text() == body


def test_invalid_changes_are_rejected(client):
    for key in ("", "a b", "bad\nkey", "x"*1201):
        assert client.post("/keys", json={"provider": "groq", "key": key}).json()["error"] == "invalid_key"
    for models in ({"other": "x"}, {"gemini": "bad name"}, {"groq": "AQ." + "x"*32}):
        assert client.patch("/api/v1/providers", json={"models": models}).is_error
    assert not keys.CONFIG_JSON.exists()


def test_local_only(client, monkeypatch):
    async def request(url, *, body=None):
        assert url.startswith("http://127.0.0.1:11434/api/")
        if url.endswith("/tags"):
            return {"models": [{"name": "tiny:local"}, {"name": "demo:cloud"},
                               {"name": "alias", "remote_host": "https://example.org"}]}
        assert body["options"]["num_predict"] == 512
        assert body["model"] == "tiny:local"
        return {"message": {"content": "OK"}}

    monkeypatch.setattr(models, "request", request)
    assert client.post("/models", json={"provider":"ollama"}).json()["models"] == ["tiny:local"]
    chat = {"mode":"ollama", "model":"tiny:local", "message":"hello", "max_tokens":512}
    assert client.post("/chat", json=chat).json() == {"reply":"OK"}
    chat["model"] = "alias"
    assert client.post("/chat", json=chat).json()["error"] == "ollama_missing"


@pytest.mark.parametrize("provider", list(models.ENDPOINTS))
def test_hosted_context(client, monkeypatch, provider):
    monkeypatch.setattr(keys, "get", lambda chosen, _: "test-" + chosen)

    async def request(url, *, body, key):
        base = "https://test.invalid/v1" if provider=="custom" else models.ENDPOINTS[provider].format(account="a"*32)
        assert url == base + "/chat/completions"
        assert key == "test-" + provider
        assert body["temperature"] == .4
        assert "keep it short" in body["messages"][0]["content"]
        assert [m["content"] for m in body["messages"][1:]] == ["hello", "hi", "next"]
        return {"choices":[{"message":{"content":"OK"}}]}

    monkeypatch.setattr(models, "request", request)
    response = client.post("/chat", json={
        "mode": provider, "model":"sample:free", "temperature":.4,
        "message":"next", "instructions":"keep it short",
        "history":[{"question":"hello", "answer":"hi"}],
    })
    assert response.json() == {"reply":"OK"}
    assert "fake-groq-key" not in client.get("/capabilities").text


def test_tool_guards(client):
    assert client.post("/launch", json={"app":"notepad","confirmed":False}).status_code == 422
    assert client.post("/launch", json={"app":"unknown","confirmed":True}).status_code == 422
    result = client.post("/chat", json={"mode":"openrouter", "model":"paid", "message":"hi"})
    assert result.json()["error"] == "free_only"


NEW_PROVIDERS = ("anthropic","deepseek","xai","cerebras","nvidia","sambanova",
                 "together","fireworks","cohere","zai")


def test_catalogs_streaming_and_spending(client, monkeypatch):
    assert set(get_args(keys.Hosted)) == set(models.ENDPOINTS)
    fake = {p:{"api_key":f"fake-key-{p}","model":"sample:free"} for p in NEW_PROVIDERS}
    keys.CONFIG_JSON.write_text(json.dumps({"providers":fake}))
    caps = client.get("/api/v1/providers")
    assert "fake-key-" not in caps.text
    assert set(caps.json()["public_catalogs"]) == set(models.PUBLIC_CATALOGS)
    original = httpx.AsyncClient

    def transport(req):
        url = str(req.url)
        key = fake[provider]["api_key"]
        base = models.ENDPOINTS[provider]
        if req.method=="POST":
            assert url==base+"/chat/completions"
            assert req.headers["authorization"]=="Bearer "+key
            assert json.loads(req.content)["stream"] is True
            return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"Hello"}}]}\n\ndata: [DONE]\n\n')
        if provider in models.PUBLIC_CATALOGS:
            assert url==models.PUBLIC_CATALOGS[provider] and "authorization" not in req.headers
        elif provider=="anthropic":
            assert req.headers["x-api-key"]==key and "anthropic-version" in req.headers
            assert "authorization" not in req.headers
        else:
            assert req.headers["authorization"]=="Bearer "+key
        if provider=="cohere":
            assert url=="https://api.cohere.ai/v1/models?endpoint=chat"
            return httpx.Response(200,json={"models":[{"name":"sample:free"}]})
        if provider=="together":
            return httpx.Response(200,json=[{"id":"sample:free","type":"chat"},{"id":"image","type":"image"}])
        return httpx.Response(200,json={"data":[{"id":"sample:free"}]})

    monkeypatch.setattr(httpx,"AsyncClient",lambda **kw:original(transport=httpx.MockTransport(transport),**kw))
    for provider in NEW_PROVIDERS:
        assert caps.json()["keys"][provider]=="json"
        result = client.post("/api/v1/models",json={"provider":provider})
        assert result.json()["models"]==["sample:free"]
        body = {"mode":provider,"message":"hello","model":"sample:free"}
        assert client.post("/api/v1/chat",json=body).json()["reply"]=="Hello"
        for flags, code in [({"model":"unapproved"},"free_only"),({"local_only":True},"private_only")]:
            assert client.post("/api/v1/chat",json={**body,**flags}).json()["error"]==code


def test_free_key_discovers_chat_models_and_tracks_replacement(client, monkeypatch):
    async def catalog(url, *, key):
        assert url == models.ENDPOINTS["groq"] + "/models"
        assert key == "fake-free-key"
        return {"data": [{"id": name} for name in (
            "chat-1", "org/coder-2", "whisper-large", "model-embed", "sample:free", "fake-free-key",
        )]}

    monkeypatch.setattr(models, "request", catalog)
    path = "/api/v1/providers/credentials"
    saved = client.post(path, json={"provider":"groq", "key":"fake-free-key", "billing_disabled":True})
    assert saved.is_success and "fake-free-key" not in saved.text
    assert saved.json()["free_models"] == ["groq/chat-1", "groq/org/coder-2"]
    assert client.get("/api/v1/providers").json()["free_models"] == saved.json()["free_models"]
    preview = {"message":"Write code", "mode":"groq", "model":"org/coder-2"}
    route = "/api/v1/routing/preview"
    assert client.post(route, json=preview).json()["pricing"] == "confirmed_free"
    assert client.post(route, json={**preview, "local_only":True}).json()["error"] == "private_only"
    assert client.post(path, json={"provider":"groq", "key":"different-key"}).json()["free_models"] == []
    assert client.post(route, json=preview).json()["error"] == "free_only"


def test_free_key_fails_closed(client, monkeypatch):
    async def catalog(url, *, key):
        return {"data": [{"id":"whisper-large"}]}

    monkeypatch.setattr(models, "request", catalog)
    path = "/api/v1/providers/credentials"
    body = {"provider":"groq", "key":"fake-free-key", "billing_disabled":True}
    assert client.post(path, json=body).json()["error"] == "no_chat_models"
    assert client.get("/api/v1/providers").json()["keys"]["groq"] == "env"
    assert client.post(path, json={**body, "provider":"openai"}).json()["error"] == "free_only"
    assert client.post(path, json={**body, "provider":"nvidia"}).json()["error"] == "invalid_nvidia_key"


def test_enable_saved_key_without_replacing_it(client, monkeypatch):
    async def catalog(url, *, key):
        assert key == "saved-test-key"
        return {"data":[{"id":"openai/gpt-oss-120b"},{"id":"canopylabs/orpheus-v1-english"}]}

    monkeypatch.setattr(models, "request", catalog)
    path = "/api/v1/providers/credentials"
    assert client.post(path, json={"provider":"groq","key":"saved-test-key"}).is_success
    enabled = client.post(path, json={"provider":"groq","key":None,"billing_disabled":True})
    assert enabled.json()["free_models"] == ["groq/openai/gpt-oss-120b"]
    assert enabled.json()["keys"]["groq"] == "json"
    assert "saved-test-key" not in enabled.text
    removed = client.post(path, json={"provider":"groq","key":None})
    assert removed.json()["keys"]["groq"] == "env"
    assert removed.json()["free_models"] == []


def test_new_providers_never_assumed_free():
    settings = Settings(_env_file=None,api_token="fake"*10)
    for p in NEW_PROVIDERS:
        assert models.pricing(p,"model:free",settings)=="blocked"
        settings.free_models.add(f"{p}/model")
        price = "confirmed_free" if p in models.FREE_CONFIGURABLE else "blocked"
        assert models.pricing(p,"model",settings)==price
        settings.manual_billable_models.add(f"{p}/model")
        assert models.pricing(p,"model",settings)=="manual_only"


def test_windows_save_verifies_and_removes_json_key(client, monkeypatch):
    vault = FakeWindowsCredentials()
    monkeypatch.setattr(keys, "win32cred", vault)
    response = client.post("/api/v1/providers/credentials", json={"provider": "groq", "key": "fake-windows-new"})
    assert response.is_success
    assert response.json()["keys"]["groq"] == "windows"
    assert keys.read_config()["providers"]["groq"]["api_key"] == ""
    assert vault.values["WOOD/groq"].decode("utf-16-le") == "fake-windows-new"
    assert "fake-windows-new" not in response.text
    assert "fake-windows-new" not in keys.CONFIG_JSON.read_text(encoding="utf-8")


def test_existing_json_key_migrates_only_after_readback(client, monkeypatch):
    vault = FakeWindowsCredentials()
    monkeypatch.setattr(keys, "win32cred", vault)
    keys.CONFIG_JSON.write_text(json.dumps({"providers": {
        "gemini": {"api_key": "fake-original", "model": "flash"},
    }}), encoding="utf-8")
    response = client.get("/api/v1/providers")
    assert response.json()["keys"]["gemini"] == "windows"
    assert response.json()["models"]["gemini"] == "flash"
    assert keys.read_config()["providers"]["gemini"] == {"api_key": "", "model": "flash"}
    assert vault.values["WOOD/gemini"].decode("utf-16-le") == "fake-original"
    assert "fake-original" not in response.text
    assert "fake-original" not in keys.CONFIG_JSON.read_text(encoding="utf-8")


def test_failed_windows_verification_preserves_json_and_warns(client, monkeypatch):
    vault = FakeWindowsCredentials()
    vault.corrupt_writes = True
    monkeypatch.setattr(keys, "win32cred", vault)
    keys.CONFIG_JSON.write_text(json.dumps({"providers": {
        "gemini": {"api_key": "fake-original", "model": "flash"},
    }}), encoding="utf-8")
    response = client.get("/api/v1/providers")
    assert response.json()["keys"]["gemini"] == "json"
    assert response.json()["key_warnings"]["gemini"] == "windows_verification_failed"
    assert keys.read_config()["providers"]["gemini"]["api_key"] == "fake-original"
    assert "fake-original" not in response.text


def test_failed_windows_save_keeps_new_key_in_json(client, monkeypatch):
    vault = FakeWindowsCredentials()
    vault.fail_writes = True
    monkeypatch.setattr(keys, "win32cred", vault)
    response = client.post("/api/v1/providers/credentials", json={"provider": "groq", "key": "fake-fallback"})
    assert response.is_success
    assert response.json()["keys"]["groq"] == "json"
    assert response.json()["key_warnings"]["groq"] == "windows_verification_failed"
    assert keys.read_config()["providers"]["groq"]["api_key"] == "fake-fallback"
    assert "fake-fallback" not in response.text


def test_removal_deletes_windows_and_json_copies(client, monkeypatch):
    vault = FakeWindowsCredentials()
    vault.values["WOOD/groq"] = "fake-both-copies".encode("utf-16-le")
    monkeypatch.setattr(keys, "win32cred", vault)
    keys.CONFIG_JSON.write_text(json.dumps({"providers": {
        "groq": {"api_key": "fake-both-copies", "model": "sample:free"},
    }}), encoding="utf-8")
    response = client.post("/api/v1/providers/credentials", json={
        "provider": "groq", "key": None, "remove_windows": True,
    })
    assert response.is_success
    assert "WOOD/groq" not in vault.values
    assert keys.read_config()["providers"]["groq"] == {"api_key": "", "model": "sample:free"}
    assert "fake-both-copies" not in response.text
