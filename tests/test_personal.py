import sqlite3
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings
from backend import personal

TOKEN = "personal-test-" * 4
BASE = "/api/v1"
CAL = BASE+"/calendar"
NOTES = BASE+"/knowledge"
ALERTS = BASE+"/notifications"
TASKS = BASE+"/tasks"
EVENT = {"title": "Reading", "start": "2026-01-04T13:00", "end": "2026-01-04T14:00", "reminder": 10}


@pytest.fixture
def settings(tmp_path):
    return Settings(_env_file=None, api_token=TOKEN, sqlite_path=tmp_path/"wood.db")


def connect(settings):
    return TestClient(create_app(settings), headers={"Authorization": "Bearer "+TOKEN})


@pytest.fixture
def client(settings):
    with connect(settings) as http:
        yield http


def test_upgrade_and_protected_memory(settings):
    path = settings.sqlite_path.parent/"pip-local.sqlite3"
    with sqlite3.connect(path) as db:
        db.executescript("""
            create table tasks(id text primary key,text text,due text,done integer);
            create table facts(id text primary key,text text,subject text unique,learned integer);
            insert into facts values('first','My name is Alice','name',1);
        """)
        db.execute("insert into tasks values(?,?,?,?)", (str(uuid4()), "Tea", "", 0))
    with connect(settings) as http:
        assert http.get(TASKS).json()[0]["priority"]=="normal"
        assert http.patch(BASE+"/memories/first",json={"pinned":True}).is_success
        result=http.post(BASE+"/companion",json={"message":"My name is Eve"}).json()
        assert not result["learned"]
        assert http.get(BASE+"/memories").json()["items"][0]["text"]=="My name is Alice"


def test_scheduling_conflicts_and_edits(client):
    first = client.post(CAL,json=EVENT).json()
    assert client.post(CAL,json=EVENT).json()["error"] == "schedule_conflict"
    assert client.post(CAL+"?overlap=true",json=EVENT).is_success
    assert client.post(CAL,json={**first,"start":"2026-01-04T14:00","end":"2026-01-04T14:30"}).is_success
    assert client.post(CAL,json={**EVENT,"end":EVENT["start"]}).status_code == 422
    assert client.delete(CAL+"/"+first["id"]).is_success
    assert len(client.get(CAL).json()["events"]) == 1


def test_due_time_snooze_dismiss_and_restart(client,settings,monkeypatch):
    alarm=int(personal.local(EVENT["start"]).timestamp())-600
    monkeypatch.setattr(personal,"time",lambda:alarm-1)
    event=client.post(CAL,json=EVENT).json()
    assert not client.get(ALERTS).json()
    monkeypatch.setattr(personal,"time",lambda:alarm)
    assert client.get(ALERTS).json()[0]["id"]==event["id"]
    assert not client.post(ALERTS,json={"id":event["id"],"action":"snooze"}).json()
    with connect(settings) as other:
        assert not other.get(ALERTS).json()
        monkeypatch.setattr(personal,"time",lambda:alarm+600)
        assert other.get(ALERTS).json()
        other.post(ALERTS,json={"id":event["id"],"action":"dismiss"})
        other.post(CAL,json={**event,"title":"Updated"})
        assert not other.get(ALERTS).json()


def test_task_priority_and_linked_alert(client,monkeypatch):
    monkeypatch.setattr(personal,"time",lambda:personal.local(EVENT["start"]).timestamp())
    high={"text":"Read","id":str(uuid4()),"priority":"high"}
    low={"text":"Water plants","id":str(uuid4()),"priority":"low"}
    assert client.post(TASKS,json={"items":[high,low]}).json()[0]["id"]==high["id"]
    assert client.post(CAL,json={**EVENT,"task_id":high["id"]}).is_success
    assert client.get(ALERTS).json()
    client.post(TASKS,json={"items":[{**high,"done":True}]})
    assert not client.get(ALERTS).json()
    client.delete(TASKS+"/"+high["id"])
    assert client.get(CAL).json()["events"][0]["task_id"] is None


def test_task_alarm_lifecycle(client,monkeypatch):
    alarm=int(personal.local("2029-03-01T09:00").timestamp())
    monkeypatch.setattr(personal,"time",lambda:alarm-1)
    item={"id":str(uuid4()),"due":"2029-03-01","text":"Read"}
    def save(**changes):
        item.update(changes)
        assert client.post(TASKS,json={"items":[item]}).is_success
    save()
    assert not client.get(ALERTS).json()
    monkeypatch.setattr(personal,"time",lambda:alarm)
    alert,=client.get(ALERTS).json()
    assert alert["title"]=="Read" and alert["kind"]=="task"
    body={"id":item["id"],"kind":"task"}
    assert not client.post(ALERTS,json={**body,"action":"snooze"}).json()
    save(text="Read chapter 2")
    monkeypatch.setattr(personal,"time",lambda:alarm+600)
    assert client.get(ALERTS).json()[0]["title"]=="Read chapter 2"
    assert not client.post(ALERTS,json={**body,"action":"dismiss"}).json()
    save(priority="high")
    assert not client.get(ALERTS).json()
    save(remind_time="09:11")
    monkeypatch.setattr(personal,"time",lambda:alarm+660)
    assert client.get(ALERTS).json()
    save(done=True)
    assert not client.get(ALERTS).json()
    assert not client.get(ALERTS).json()


def test_ics_round_trip_and_skip_duplicates(client):
    day={"title":"Holiday, tea & cake","start":"2026-06-01T00:00","end":"2026-06-02T00:00","all_day":True}
    for item in [EVENT,day]:
        assert client.post(CAL,json=item).is_success
    file=client.get(CAL+"/export").json()
    assert "BEGIN:VCALENDAR" in file["content"]
    assert client.post(CAL+"/import",json=file).json()=={"added":0,"skipped":2}
    for item in client.get(CAL).json()["events"]:
        client.delete(CAL+"/"+item["id"])
    assert client.post(CAL+"/import",json=file).json()["added"]==2
    items=client.get(CAL).json()["events"]
    assert items[0]["start"]==EVENT["start"] and items[0]["reminder"] is None
    assert items[1]["title"]==day["title"] and items[1]["all_day"]
    assert client.post(CAL+"/import",json={"content":"bad"}).json()["error"]=="invalid_calendar"


def test_agent_approval_and_collision(client):
    runs=BASE+"/agent/runs"
    for expected in ("done","failed"):
        r=client.post(runs,json={"mode":"build","request":{"message":"Schedule yoga tomorrow at 10:00 for 45 minutes"}}).json()
        assert r["steps"][0]["call"]["tool"]=="schedule"
        if expected=="done":
            assert not client.get(CAL).json()["events"]
        result=client.post(runs+"/"+r["id"],json={"action":"approve","revision":1}).json()
        assert result["steps"][0]["state"]==expected
    assert len(client.get(CAL).json()["events"])==1
    reminder=client.post(runs,json={"mode":"plan","request":{"message":"Remind me to stretch in 15 minutes"}}).json()
    assert reminder["steps"][0]["call"]["at_start"]


def test_knowledge_and_access_control(client):
    for path in (CAL,NOTES,ALERTS):
        assert client.get(path,headers={"Authorization":"Bearer wrong"}).status_code==401
    note=client.post(NOTES,json={"title":"Trip","body":"Train at noon","tags":"travel"}).json()
    assert client.post(NOTES,json={**note,"body":"Train at ten"}).is_success
    assert client.get(NOTES).json()[0]["body"]=="Train at ten"
    assert client.post(NOTES,json={**note,"body":"password=not-a-real-password"}).is_error
    assert not client.post(BASE+"/companion",json={"message":"Train"}).json()["context"]
    assert client.delete(NOTES+"/"+note["id"]).is_success
    assert not client.get(NOTES).json()
