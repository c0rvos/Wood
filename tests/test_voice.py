from pathlib import Path
from queue import Queue
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.config import Settings
from backend.desktop import DesktopHost, ORIGIN
from backend.providers.models import ModelError
from backend.voice import Voice, VoiceAction


class Audio:
    def __init__(self):
        self.opened = Event()
        self.closed = Event()
        self.event = None

    def start(self, body):
        self.opened.set()

    def check(self):
        return self.event

    def close(self):
        self.closed.set()


def test_desktop_window_required(tmp_path: Path, monkeypatch):
    (tmp_path/"index.html").write_text("<head></head>", encoding="utf8")
    config = Settings(_env_file=None, sqlite_path=tmp_path/"data"/"test.db", api_token="test-only-"*5)
    host = DesktopHost(config, tmp_path)
    boot = host.boot
    monkeypatch.setattr("backend.voice.devices",lambda:{"voices":[],"languages":[]})
    path = "/api/v1/voice"
    local = {"X-Wood-Client":"local"}
    with TestClient(host, base_url=ORIGIN, client=("127.0.0.1", 9001)) as client:
        assert client.get(path, headers=local).status_code == 403
        assert "wood-desktop" in client.get(boot).text
        assert client.get(boot).status_code == 404
        assert client.get(path).status_code == 403
        assert client.get(path, headers=local).is_success
        body = {"action":"stop", "id":str(uuid4())}
        assert client.post(path, json=body, headers={**local,"Origin":"https://other.invalid"}).status_code == 403
        assert client.post(path, json=body, headers=local).json() == {"state":"off"}
        for action in ("approve", "execute", "run", "record"):
            assert client.post(path,json={**body,"action":action},headers=local).status_code == 422


def test_interrupt_and_explicit_stop():
    speakers = Queue()
    first, second = Audio(), Audio()
    speakers.put(first)
    speakers.put(second)
    voice = Voice(speakers.get)
    older, newer = uuid4(), uuid4()
    try:
        voice.control(VoiceAction(id=older, action="speak", text="Hello"))
        assert first.opened.wait(2)
        voice.control(VoiceAction(id=newer, action="listen"))
        assert first.closed.wait(2) and second.opened.wait(2)
        voice.control(VoiceAction(id=older, action="stop"))
        assert not second.closed.is_set()
        voice.control(VoiceAction(id=newer, action="stop"))
        assert second.closed.wait(2)
    finally:
        voice.shutdown()


def test_one_time_result_and_heartbeat(monkeypatch):
    clock = [20.]
    monkeypatch.setattr("backend.voice.monotonic",lambda:clock[0])
    source = Audio()
    source.event = {"state":"heard","text":"Plan mode"}
    voice = Voice(lambda:source)
    job = uuid4()
    try:
        voice.control(VoiceAction(id=job, action="listen"))
        assert source.closed.wait(2)
        poll = VoiceAction(id=job,action="poll")
        assert voice.control(poll)["text"] == "Plan mode"
        assert voice.control(poll) == {"state":"off"}
        source = Audio()
        voice.control(VoiceAction(id=uuid4(),action="wake"))
        assert source.opened.wait(2)
        clock[0] += 13
        assert source.closed.wait(2)
        with pytest.raises(ModelError):
            voice.control(VoiceAction(id=uuid4(),action="speak",text="password=example-secret"))
    finally:
        voice.shutdown()
