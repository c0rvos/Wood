from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.config import Settings
from backend.providers import streaming
from backend import model_router

RUNS = "/api/v1/agent/runs"
TASKS = "/api/v1/tasks"
TOKEN = "agent-test-"*4
AUTH = {"Authorization": "Bearer "+TOKEN}


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"wood.db")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), headers=AUTH) as http:
        yield http


def create(client, text, mode="build", **options):
    response = client.post(RUNS, json={"mode":mode,"request":{"message":text,**options}})
    assert response.is_success
    return response.json()


def decide(client, run, action, **params):
    return client.post(RUNS+"/"+run["id"], json={"revision":run["revision"], "action":action, **params})


def test_plan_approval_and_durable_tracking(client, settings):
    run = create(client, "Add task: Tea tomorrow; list tasks; remember: my favorite color is blue", "plan")
    assert run["state"] == "draft"
    assert decide(client, run, "approve_all").status_code == 409
    assert client.get(TASKS).json() == []
    assert client.get("/api/v1/memories").json()["items"] == []
    run = decide(client, run, "build").json()
    assert run["state"] == "review"
    assert client.get(TASKS).json() == []
    run = decide(client, run, "approve_all").json()
    assert run["state"] == "completed"
    assert all(step["approved_at"] for step in run["steps"])
    assert "Tea" in run["steps"][1]["result"]
    assert decide(client, run, "approve").status_code == 409
    with TestClient(create_app(settings), headers=AUTH) as other:
        assert other.get(RUNS+"/"+run["id"]).json() == run
        assert other.get(RUNS).json()[0]["done"] == 3
        assert other.get(TASKS).json()[0]["text"] == "Tea"
        assert len(other.get("/api/v1/memories").json()["items"]) == 1
        assert other.delete(RUNS+"/"+run["id"]+"?revision=1").status_code == 409
        assert other.delete(RUNS+"/"+run["id"]+"?revision="+str(run["revision"])).is_success
        assert len(other.get(TASKS).json()) == 1


def test_decision_cannot_replace_arguments_or_replay(client):
    draft = create(client, "Task: first")
    replacement = {"steps":[{"tool":"add_task","text":"second"}]}
    assert decide(client, draft, "approve", plan=replacement).is_error
    revised = decide(client, draft, "edit", plan=replacement).json()
    assert decide(client, draft, "approve").status_code == 409
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: decide(client,revised,"approve"),range(2)))
    assert sorted(r.status_code for r in responses) == [200,409]
    assert [t["text"] for t in client.get(TASKS).json()] == ["second"]


def test_failure_stops_batch_rejection_and_cancellation(client):
    run = create(client,"calculate 9 * 7; calculate 1 / 0; task: next; remember: a note")
    run = decide(client,run,"approve_all").json()
    assert run["steps"][0]["result"] == "63"
    assert [s["state"] for s in run["steps"]] == ["done","failed","pending","pending"]
    run = decide(client,run,"reject").json()
    run = decide(client,run,"cancel").json()
    assert run["state"] == "cancelled"
    assert run["steps"][2]["state"] == "rejected"
    assert not client.get(TASKS).json()
    assert not client.get("/api/v1/memories").json()["items"]


def test_invalid_requests(client):
    assert client.get(RUNS, headers={"Authorization":"Bearer wrong"}).status_code == 401
    assert client.post(RUNS,json={"mode":"talk","request":{"message":"task: ignored"}}).is_error
    assert client.post(RUNS,json={"mode":"build","request":{"message":"password=hello123"}}).is_error
    run = create(client,"make a garden")
    for step in [{"tool":"shell","text":"ignored"},{"tool":"calculate","text":"1+2+3"},
                 {"tool":"add_task","text":"x","extra":True},{"tool":"remember","text":"password=secret"}]:
        assert decide(client,run,"edit",plan={"steps":[step]}).is_error
    assert not client.get(TASKS).json()


def test_model_proposal_is_validated_and_does_not_execute(client, monkeypatch):
    async def installed(*args):
        return ["tiny"]
    monkeypatch.setattr(model_router,"list_models",installed)
    output = '{"steps":[{"tool":"create_note","text":"Draft agenda"}]}'
    async def generate(body,settings,usage):
        assert body.mode=="ollama" and "create_note" in body.instructions
        assert not body.history and not body.memories
        yield output
    monkeypatch.setattr(streaming,"generate",generate)
    run = create(client,"Draft a meeting agenda", strategy="auto", memories=["private"],memory_for=["ollama"])
    assert run["source"]=="tiny" and run["steps"][0]["state"]=="pending"
    assert decide(client,run,"approve").json()["steps"][0]["state"] == "done"
    for output in ('not JSON','{"steps":[{"tool":"unknown","text":"anything"}]}'):
        result = client.post(RUNS,json={"mode":"plan","request":{"strategy":"auto","message":"draft agenda"}})
        assert result.json()["error"]=="invalid_agent_plan"
    assert len(client.get(RUNS).json())==1


def test_auto_without_model_can_draft_a_local_checklist(client, monkeypatch):
    async def empty(*args):
        return []
    monkeypatch.setattr(model_router, "list_models", empty)
    run = create(client, "Plan a trip to Madrid", mode="plan", strategy="auto")
    assert run["source"] == "Local checklist"
    assert any("accommodation" in step["call"]["text"] for step in run["steps"])
    assert client.get(TASKS).json() == []


def test_tasks_import_is_idempotent(client):
    task = {"id":str(uuid4()),"text":"Walk"}
    assert client.post(TASKS,json={"items":[task],"importing":True}).is_success
    assert client.post(TASKS,json={"items":[{**task,"done":True}]}).is_success
    items = client.post(TASKS,json={"items":[task],"importing":True}).json()
    assert len(items)==1 and items[0]["done"]
    assert client.delete(TASKS+"/"+task["id"]).json()==[]
