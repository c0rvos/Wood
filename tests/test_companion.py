from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.companion import Companion
from backend.config import Settings
from backend.model_router import Generation, Selection, context


@pytest.fixture
def client(tmp_path):
    token = "companion-test-" * 3
    config = Settings(_env_file=None, api_token=token, sqlite_path=tmp_path/"wood.db")
    with TestClient(create_app(config), headers={"Authorization": "Bearer "+token}) as http:
        yield http


def talk(client, message):
    response = client.post("/api/v1/companion", json={"message": message})
    assert response.is_success
    return response.json()


def test_desktop_and_browser_share_facts_across_restarts(tmp_path, client):
    assert talk(client, "My name is Ada")["learned"]
    desktop = Companion(tmp_path/"pip-local.sqlite3")
    assert "Ada" in desktop.respond("Hello!")["fallback"]
    desktop.respond("My favorite color is green.")
    assert talk(client, "What is my favourite colour?")["reply"] == "Your favorite color is green."
    assert talk(client, "My favorite color is blue.")["learned"]
    assert "blue" in desktop.respond("What's my favorite color?")["reply"]
    assert len(desktop.state()["items"]) == 2


def test_control_memory(client):
    path = "/api/v1/memories"
    assert client.get(path, headers={"Authorization":"Bearer wrong"}).status_code == 401
    assert client.patch(path, json={"learning": False}).json()["learning"] is False
    assert not talk(client, "I like coffee")["learned"]
    assert talk(client, "Remember: I like tea")["reply"]
    assert "tea" in talk(client, "what do I like?")["reply"]
    item, = client.get(path).json()["items"]
    client.post(path, json={"id":item["id"], "text":"My dog is named Luna"})
    assert talk(client, "What is my dog?")["reply"] == "Your dog is Luna."
    assert client.delete(path+"/"+item["id"]).json()["items"] == []
    assert "Luna" not in talk(client, "What is my dog?")["reply"]


def test_no_learning_from_questions_or_secrets(client):
    for text in ["Remember what I said?", "Do I like carrots?", "I like cats but don't remember this"]:
        assert not talk(client, text)["learned"]
    for path, key in (("memories","text"), ("companion","message")):
        response = client.post("/api/v1/"+path,json={key:"Remember: password=secret0123"})
        assert response.json()["error"] == "secret_detected"
    assert not client.get("/api/v1/memories").json()["items"]


def test_only_relevant_approved_context(client):
    talk(client, "Remember: Project moonstone uses Python")
    talk(client, "Remember: My dog is named Luna")
    notes = talk(client, "Help me with moonstone")["context"]
    assert notes == ["Project moonstone uses Python"]
    body = Generation(message="hello", memories=notes, memory_for=["ollama"])
    def prompt(provider):
        route = Selection(provider=provider, model="test", pricing="local", reason="test")
        return context(body,route).messages()[0]["content"]
    assert "You are WOOD" in prompt("gemini") and "Pip" not in prompt("gemini")
    assert talk(client, "Who are you?")["fallback"].startswith("I’m WOOD")
    assert "moonstone" not in prompt("gemini")
    assert "moonstone" in prompt("ollama")
