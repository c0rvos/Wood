import base64
from io import BytesIO
import os
from unittest.mock import Mock
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from backend.api import create_app
from backend.config import Settings
from backend.control import browser, desktop, remote
from backend.providers.models import ModelError

ROOT = "/api/v1/computer/"
TOKEN = "control-test-" * 4


@pytest.fixture
def client(tmp_path):
    settings = Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"wood.db")
    with TestClient(create_app(settings), headers={"Authorization": "Bearer "+TOKEN},
                    client=("127.0.0.1", 1234)) as http:
        yield http


def test_auth_and_windows_controls(client, monkeypatch):
    for endpoint in ("files", "remote", "windows", "media", "analyze", "browser"):
        assert client.post(ROOT+endpoint, json={}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    monkeypatch.setattr(desktop, "windows", lambda: [{"pid": 50, "handle": 12}])
    body = {"action":"minimize", "pid":51, "handle":12, "confirmed":True}
    assert client.post(ROOT+"windows", json=body).status_code == 409
    assert client.post(ROOT+"windows", json={**body, "action":"close"}).status_code == 422
    assert client.post(ROOT+"media", json={"action":"mute", "confirmed":False}).status_code == 422
    assert client.post(ROOT+"media", json={"action":"key", "confirmed":True}).status_code == 422


def test_file_lifecycle_and_stale_edits(client):
    def file(action, name="draft.md", **args):
        return client.post(ROOT+"files", json={"action":action,"name":name,"confirmed":True,**args})
    assert file("create", confirmed=False).status_code == 409
    created = file("create", text="Tea 🌱").json()
    assert file("create").status_code == 409
    assert file("read").json()["text"] == "Tea 🌱"
    saved = file("save", version=created["version"], text="Updated").json()
    assert file("save", version=created["version"], text="Stale").status_code == 409
    assert file("read").json()["text"] == "Updated"
    copy = file("copy", target="second.txt", version=saved["version"]).json()
    assert file("rename", target="second.txt", version=saved["version"]).status_code == 409
    renamed = file("rename", "second.txt", target="new.txt", version=copy["version"]).json()
    archived = file("archive", "new.txt", version=renamed["version"]).json()
    assert file("read", "new.txt").status_code == 409
    assert any(r["archived"] for r in client.get(ROOT+"files").json())
    assert file("restore", "new.txt", version=archived["version"]).is_success
    assert file("read", "new.txt").json()["text"] == "Updated"


def test_file_boundaries(client, tmp_path):
    url = ROOT+"files"
    for name in ("../outside.txt", "C:\\notes.txt", "note.txt:stream.txt", "CON.txt", ".env", "run.bat"):
        body = {"action":"create", "confirmed":True, "name":name}
        assert client.post(url, json=body).json()["error"] == "file_denied"
    body = {"action":"create","confirmed":True,"name":"note.txt"}
    assert client.post(url, json={**body,"text":"password=example-secret"}).json()["error"] == "secret_detected"
    assert client.post(url, json={**body,"text":"🌱"*40000}).json()["error"] == "file_too_large"
    assert client.get(url).json() == []
    source = tmp_path/"outside.txt"
    source.write_text("Private", encoding="utf8")
    os.link(source, tmp_path/"files-local"/"link.txt")
    assert client.post(url, json={"name":"link.txt","action":"read"}).json()["error"] == "file_denied"
    assert client.get(url).json() == []


def test_file_listing_skips_names_rejected_by_path(client, tmp_path):
    root = tmp_path/"files-local"
    root.mkdir()
    for name in ("CON.txt", "foo..txt", "valid.txt"):
        (root/name).write_text("x", encoding="utf8")
    assert [row["name"] for row in client.get(ROOT+"files").json()] == ["valid.txt"]
    for name in ("CON.txt", "foo..txt"):
        assert client.post(ROOT+"files", json={"action":"read", "name":name}).json()["error"] == "file_denied"


def test_snapshot_accepts_images_only(client):
    url = ROOT+"analyze"
    assert client.post(url, json={"image":"not a picture"}).json()["error"] == "invalid_frame"
    stream = BytesIO()
    Image.new("RGB", (240,100), "#156441").save(stream, format="PNG")
    result = client.post(url, json={"image":base64.b64encode(stream.getvalue()).decode()}).json()
    assert result["colors"] == ["#156441"]
    assert result["width"] == 240 and result["height"] == 100
    assert "image" not in result


def test_research_scope_and_redirects(client):
    url = ROOT+"browser"
    body = {"action":"search", "session":str(uuid4())}
    assert client.post(url, json={**body,"site":"other"}).status_code == 422
    assert client.post(url, json={**body,"action":"run_script"}).status_code == 422
    assert client.post(url, json={**body,"query":"password=example-secret"}).json()["error"] == "invalid_search"
    assert client.post(url, json={**body,"action":"read"}).json()["error"] == "browser_expired"
    for link in ("file:///demo", "http://docs.python.org", "https://localhost/", "https://docs.python.org.other/"):
        assert not browser.permitted(link)
    assert browser.permitted("https://docs.python.org/3/")
    calls = []
    class Route:
        class request:
            url = "https://docs.python.org/3/"
            method = "GET"
            resource_type = "document"
        def fetch(self, url, **options):
            assert options["max_redirects"] == 0
            calls.append(url)
            return Mock(status=302, headers={"location":"https://other.invalid/"})
        def abort(self):
            calls.append("blocked")
    browser.guard(Route())
    assert calls == [Route.request.url, "blocked"]


def test_phone_isolated_approval_and_revoke(client, monkeypatch):
    # Exercise both HTTP services using loopback only and a fake Windows adapter.
    monkeypatch.setattr(remote, "addresses", lambda:["127.0.0.1"])
    monkeypatch.setattr(remote, "private_ip", lambda host:host=="127.0.0.1")
    delivered = []
    monkeypatch.setattr(remote, "media", lambda cmd:delivered.append(cmd.action))
    session = str(uuid4())
    def pc(action, **params):
        return client.post(ROOT+"remote", json={"session":session, "action":action, **params})
    assert pc("start", address="0.0.0.0").is_error
    start = pc("start", address="127.0.0.1").json()
    assert start["qr"] and start["state"] == "waiting"
    assert start["url"].startswith("https://")
    assert len(start["fingerprint"]) == 64
    assert pc("start", address="127.0.0.1").status_code == 409
    # The test intentionally uses the expected self-signed certificate; production
    # phone browsers must compare its fingerprint instead of disabling verification.
    with httpx.Client(base_url=start["url"], headers={"Origin":start["url"]}, trust_env=False, verify=False) as phone:
        assert phone.get("/").is_success
        assert phone.get(ROOT+"files").status_code == 403
        assert phone.post("/", json={"action":"join"}, headers={"Origin":"https://other.invalid"}).status_code == 403
        ticket = phone.post("/", json={"action":"join"}).json()
        def send(action, **params):
            return phone.post("/", json={"token":ticket["token"], "action":action, **params})
        assert send("louder").status_code == 403
        assert pc("check").json()["state"] == "verify"
        assert pc("pair", code=ticket["code"]).json()["state"] == "paired"
        assert send("approve").status_code == 403
        assert send("check", token="x"*43).status_code == 403
        assert send("play_pause").json()["result"] == "pending"
        assert send("mute").status_code == 403
        request = pc("check").json()["pending"]
        assert request["action"] == "play_pause"
        assert pc("approve", request=str(uuid4())).status_code == 409
        assert delivered == []
        assert pc("approve", request=request["id"]).is_success
        assert pc("approve", request=request["id"]).status_code == 409
        assert delivered == ["play_pause"]
        assert send("check").json()["result"] == "approved"
        assert pc("stop").json()["state"] == "off"
        assert pc("check").status_code == 409


def test_request_timeout_and_owner_heartbeat(monkeypatch):
    now = 100.
    monkeypatch.setattr(remote, "monotonic", lambda:now)
    sid = uuid4()
    session = remote.Session(sid, "https://127.0.0.1:1111", "a"*64)
    def owner(action, **params):
        return session.owner(remote.OwnerAction(session=sid, action=action, **params))
    def guest(**params):
        return session.guest("127.0.0.1", remote.GuestAction(**params))
    ticket = guest(action="join")
    owner("pair", code=ticket["code"])
    guest(action="mute", token=ticket["token"])
    request = owner("check")["pending"]
    now += 15
    owner("check")
    now += 16
    with pytest.raises(ModelError):
        owner("approve", request=request["id"])
    assert owner("check")["result"] == "expired"
    now += 21
    assert not session.active()
    with pytest.raises(ValueError):
        guest(action="check", token=ticket["token"])


def test_remote_rejects_plain_http(monkeypatch):
    monkeypatch.setattr(remote, "private_ip", lambda host: host == "127.0.0.1")
    session = remote.Session(uuid4(), "https://127.0.0.1:1111", "a"*64)
    phone = TestClient(session, base_url="http://127.0.0.1:1111", client=("127.0.0.1", 1234))
    assert phone.get("/").status_code == 403


def test_tls_start_failure_does_not_fall_back(client, monkeypatch):
    monkeypatch.setattr(remote, "addresses", lambda: ["127.0.0.1"])
    monkeypatch.setattr(remote, "private_ip", lambda host: host == "127.0.0.1")
    def fail_certificate(_host, _root):
        raise RuntimeError("TLS unavailable")
    monkeypatch.setattr(remote, "certificate", fail_certificate)
    session = str(uuid4())
    response = client.post(ROOT+"remote", json={"session": session, "action": "start", "address": "127.0.0.1"})
    assert response.status_code == 503
    assert client.post(ROOT+"remote", json={"session": session, "action": "check"}).status_code == 409
