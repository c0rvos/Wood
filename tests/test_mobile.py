from time import monotonic
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.cloud import ROUTES
from backend.config import Settings
from backend import mobile
from backend.providers import keys
from backend.providers.models import ModelError


@pytest.fixture
def linked(tmp_path,monkeypatch):
    async def no_local(*_args, **_kwargs):
        raise ModelError("magnitude_offline")
    monkeypatch.setattr(keys,"get",lambda *_:None)
    monkeypatch.setattr(mobile.models,"local_task",no_local)
    monkeypatch.setattr(mobile,"addresses",lambda:["127.0.0.1"])
    monkeypatch.setattr(mobile,"private_ip",lambda host:host=="127.0.0.1")
    cfg=Settings(_env_file=None,api_token="test"*10,sqlite_path=tmp_path/"data.db")
    app=create_app(cfg,picker=lambda:None)
    links=[]
    original=mobile.Mobile.start
    def start(self,host):
        original(self,host)
        links.append(self.link)
    monkeypatch.setattr(mobile.Mobile,"start",start)
    with TestClient(app,headers={"Authorization":"Bearer "+"test"*10}) as pc:
        assert pc.post("/api/v1/mobile",json={"action":"start","address":"127.0.0.1"}).is_success
        link=links[0]
        phone=TestClient(link,base_url="https://"+link.host,client=("127.0.0.1",40002))
        phone.headers["authorization"]="Bearer "+link.ticket
        yield pc,phone,link


def approve(pc,phone):
    start=phone.post("/sync",json={"action":"join"}).json()
    assert phone.post("/sync",json={"action":"join"}).status_code==403
    phone.headers["authorization"]="Bearer "+start["token"]
    assert phone.post("/sync",json={"action":"sync"}).json()=={"state":"confirm"}
    assert pc.post("/api/v1/mobile",json={"action":"approve","code":start["code"]}).is_success


def test_clock_requires_both_devices_and_acknowledged_versions(linked):
    pc,phone,link=linked
    approve(pc,phone)
    def sync(version=""):
        return phone.post("/sync",json={"action":"sync","version":version}).json()
    first=sync()
    assert first["state"]!="synced"
    v=first["version"]
    assert pc.get("/api/v1/mobile",params={"ack":v}).json()["state"]=="syncing"
    assert sync(v)=={"state":"synced","version":v}
    tid=str(uuid4())
    pc.post("/api/v1/tasks",json={"items":[{"id":tid,"text":"Buy tea"}]})
    next_data=sync(v)
    assert next_data["state"]=="syncing" and next_data["tasks"][0]["text"]=="Buy tea"
    assert phone.post("/sync",json={"action":"toggle","task":tid,"done":True}).is_success
    assert pc.get("/api/v1/tasks").json()[0]["done"]
    assert phone.post("/sync",json={"action":"remember","text":"My name is Ada"}).is_success
    result=phone.post("/sync",json={"action":"chat","text":"What is my name?"}).json()
    cid=result["conversation"]
    assert "Ada" in pc.get(f"/api/v1/conversations/{cid}/messages").json()[0]["answer"]
    assert phone.post("/sync",json={"action":"chat","conversation":cid,"expected":2,"text":"Hi"}).status_code==409
    pc.delete(f"/api/v1/conversations/{cid}?revision=1")
    assert sync()["chats"]==[]
    v=sync()["version"]
    pc.get("/api/v1/mobile",params={"ack":v})
    assert sync(v)["state"]=="synced"
    link.last_phone=monotonic()-15
    assert pc.get("/api/v1/mobile",params={"ack":v}).json()["state"]=="waiting"
    assert pc.post("/api/v1/mobile",json={"action":"stop"}).is_success
    assert phone.post("/sync",json={"action":"sync"}).status_code==403


def test_private_mobile_boundary(linked):
    pc,phone,link=linked
    assert not ROUTES.fullmatch("/api/v1/mobile")
    assert phone.post("/api/v1/providers",json={}).status_code==403
    assert phone.post("/sync",json={"action":"sync"}).status_code==403
    approve(pc,phone)
    for bad in [dict(action="launch"),dict(action="chat",text="hello",provider="openai"),
                dict(action="add",text="password=hunter999"),dict(action="remember",text="")]:
        assert phone.post("/sync",json=bad).status_code==400
    assert phone.post("/sync",headers={"origin":"https://example.com"},json={"action":"sync"}).status_code==403
    assert phone.post("/sync",headers={"authorization":"Bearer wrong"},json={"action":"sync"}).status_code==403
    link.deadline=monotonic()-1
    assert phone.post("/sync",json={"action":"sync"}).status_code==403


def test_phone_can_propose_but_cannot_approve_calendar(linked):
    pc,phone,link=linked
    approve(pc,phone)
    r=phone.post("/sync",json={"action":"chat","text":"Dentist appointment on 12/Jun/27 at 3 pm"}).json()
    snapshot=phone.post("/sync",json={"action":"sync","conversation":r["conversation"]}).json()
    assert "Approval required" in snapshot["turns"][0]["answer"]
    rid=pc.get("/api/v1/agent/runs").json()[0]["id"]
    path="/api/v1/agent/runs/"+rid
    assert pc.get(path).json()["steps"][0]["call"]["due"]=="2027-06-12T15:00"
    assert phone.post("/sync",json={"action":"approve","request":rid}).status_code==400
    assert not pc.get("/api/v1/calendar").json()["events"]
    assert pc.post(path,json={"action":"approve","revision":1}).json()["state"]=="completed"


def test_reject_wrong_phone(linked):
    pc,phone,link=linked
    code=phone.post("/sync",json={"action":"join"}).json()["code"]
    bad="000000" if code!="000000" else "111111"
    assert pc.post("/api/v1/mobile",json={"action":"approve","code":bad}).status_code==409
    assert not link.active()


def test_paired_workspace_shares_one_profile_and_only_permitted_routes(linked):
    pc,phone,link=linked
    def workspace(route,method="GET",body=None):
        return phone.post("/workspace/v1/"+route,json=body or {},headers={"X-Wood-Method":method})
    start=phone.post("/sync",json={"action":"join","workspace":True}).json()
    phone.headers["authorization"]="Bearer "+start["token"]
    assert workspace("tasks").status_code==403
    assert pc.get("/api/v1/mobile").json()["workspace"]
    assert pc.post("/api/v1/mobile",json={"action":"approve","code":start["code"]}).is_success
    for route,method in [("providers/credentials","POST"),("providers","PATCH"),("computer/windows","POST"),
                         ("mobile","GET"),("developer","POST"),("backup","POST"),("tasks/../providers","PATCH")]:
        assert workspace(route,method).status_code==403
    assert workspace("auth/me").json()["storage"]=="local"
    link.settings.manual_billable_models.add("groq/manual-test")
    preview=workspace("routing/preview","POST",{"message":"Hello","mode":"groq","model":"manual-test"})
    assert preview.json()["error"]=="free_only"
    for text in ["Add task: order coffee tomorrow at 2 pm","Schedule lunch on 2031-02-01 at noon"]:
        result=workspace("assistant/resolve","POST",{"message":text})
        assert result.json()["saved"] in ("task","event")
    data=phone.post("/sync",json={"action":"sync","workspace":True}).json()
    assert {a["title"] for a in data["alarms"]}=={"order coffee","lunch"}
    assert pc.get("/api/v1/calendar").json()["events"][0]["title"]=="lunch"
    assert pc.get("/api/v1/tasks").json()[0]["remind_time"]=="14:00"
    task,=workspace("tasks").json()
    assert workspace("tasks","POST",{"items":[{**task,"done":True}]}).is_success
    assert pc.get("/api/v1/tasks").json()[0]["done"]
    fresh=phone.post("/sync",json={"action":"sync","workspace":True,"version":data["version"]}).json()
    assert [a["title"] for a in fresh["alarms"]]==["lunch"]
    follow={"message":"add it","previous_question":"I need to work on TP on Sunday, remind me"}
    assert workspace("assistant/resolve","POST",follow).json()["saved"]=="task"
    assert pc.get("/api/v1/tasks").json()[0]["text"]=="work on TP"
    pc.post("/api/v1/knowledge",json={"title":"Shared","body":"Tea"})
    assert workspace("knowledge").json()[0]["body"]=="Tea"
    assert pc.post("/api/v1/mobile",json={"action":"stop"}).is_success
    assert workspace("tasks").status_code==403


def test_phone_actions_revalidate_and_consume_once(linked):
    pc,phone,link=linked
    approve(pc,phone)
    def sync():
        return phone.post("/sync",json={"action":"sync","tools":True,"battery":73}).json()
    def request(tool="camera",text=""):
        return pc.post("/api/v1/mobile",json={"action":"request","tool":tool,"text":text})
    assert request().status_code==409
    sync()
    assert request("shell").status_code==422
    assert request("share","password=secret123").status_code==409
    assert request("share","Note from PC").is_success
    item=sync()["request"]
    assert request().status_code==409
    accept={"action":"accept","request":item["id"]}
    assert phone.post("/sync",json=accept).json()["launch"]==item
    assert phone.post("/sync",json=accept).status_code==409
    assert phone.post("/sync",json={**accept,"action":"result","done":True}).is_success
    assert request().is_success
    item=sync()["request"]
    link.expires=monotonic()-1
    assert phone.post("/sync",json={"action":"accept","request":item["id"]}).status_code==409


def test_mobile_review_and_attachment_limits(linked, monkeypatch):
    import base64
    import json
    from backend.providers.models import ModelError

    pc, phone, link = linked
    approve(pc, phone)
    seen = []

    async def fake_models(provider, settings):
        assert provider == "ollama"
        return ["embed-model", "coder:test"]

    async def fake_complete(body, settings):
        seen.append(body)
        return "Guard the empty array before indexing."

    monkeypatch.setattr(mobile.models, "list_models", fake_models)
    monkeypatch.setattr(mobile.models, "complete", fake_complete)
    reviewed = phone.post("/sync", json={"action":"review", "text":"const first = values[0]"})
    assert reviewed.status_code == 200
    assert reviewed.json()["review"] == "coder:test\nGuard the empty array before indexing."
    assert seen[0].model == "coder:test" and seen[0].mode == "ollama"

    for bad in [dict(action="review", text="api_key=ABCDEFGH12345678"),
                dict(action="review", text="x"*8001),
                dict(action="analyze", text="hi"),
                dict(action="analyze", text="x"*1801,
                     attachment={"name":"a.txt", "data":base64.b64encode(b"hello").decode()})]:
        assert phone.post("/sync", json=bad).status_code == 400
    assert len(seen) == 1

    # An unapproved or wrong-bearer oversized request is refused before body work.
    big = json.dumps({"action":"analyze", "text":"a"*70000}).encode()
    assert phone.post("/sync", content=big, headers={"content-type":"application/json",
        "authorization":"Bearer wrong"}).status_code == 403

    text = base64.b64encode(b"Maple harvest rose 18 percent in March.").decode()
    done = phone.post("/sync", json={"action":"analyze", "text":"Summarize",
        "attachment":{"name":"notes.txt", "data":text}})
    assert done.status_code == 200, done.text
    cid = done.json()["conversation"]
    synced = phone.post("/sync", json={"action":"sync", "conversation":cid, "version":""}).json()
    assert synced["revision"] == 1 and synced["turns"][0]["label"] == "WOOD · local inspection"
    assert "Maple harvest" in synced["turns"][0]["answer"] and "notes.txt" in synced["turns"][0]["question"]

    assert phone.post("/sync", json={"action":"analyze", "text":"Again", "conversation":cid,
        "expected":0, "attachment":{"name":"notes.txt", "data":text}}).status_code == 409
    assert phone.post("/sync", json={"action":"analyze", "text":"Again", "conversation":cid,
        "expected":9, "attachment":{"name":"notes.txt", "data":text}}).status_code == 409
    assert phone.post("/sync", json={"action":"analyze", "text":"",
        "attachment":{"name":"secret.txt", "data":base64.b64encode(b"password=hunter999").decode()}}).status_code == 400
    after = phone.post("/sync", json={"action":"sync", "conversation":cid, "version":""}).json()
    assert after["revision"] == 1

    async def offline_models(*_):
        raise ModelError("ollama_offline")
    monkeypatch.setattr(mobile.models, "list_models", offline_models)
    unavailable = phone.post("/sync", json={"action":"review", "text":"print(1)"})
    assert unavailable.status_code == 200 and "No reply" in unavailable.json()["review"]
