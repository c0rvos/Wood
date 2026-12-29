from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.automation import Workflows
from backend.backup import create, recover
from backend.cloud import Cloud
from backend.companion import Companion
from backend.config import Settings
from backend.personal import ZONE

BASE="/api/v1/"
FLOW=BASE+"workflows"


@pytest.fixture
def owner(tmp_path):
    settings=Settings(_env_file=None,api_token="test-token"*5,sqlite_path=tmp_path/"wood.sqlite3")
    with TestClient(create_app(settings),headers={"Authorization":"Bearer "+"test-token"*5}) as client:
        yield client, Workflows(Companion(tmp_path/"pip-local.sqlite3"))


def test_schedule_once_review_and_revisions(owner):
    client,engine=owner
    body={"name":"Check in","schedule":"weekdays","enabled":True,"at":"23:59",
          "steps":[{"kind":"focus"},{"kind":"task","text":"Review {today}"}]}
    result=client.post(FLOW,json={"action":"save","flow":body}).json()
    fid=result["flows"][0]["id"]
    before=datetime(2040,1,2,23,58,tzinfo=ZONE)
    assert before.weekday()==0
    engine.tick(before)
    engine.tick(before-timedelta(days=1)+timedelta(minutes=1))
    assert not client.get(FLOW).json()["digests"]
    with ThreadPoolExecutor(3) as queue:
        list(queue.map(engine.tick,[before+timedelta(minutes=1)]*3))
    data=client.get(FLOW).json()
    assert len(data["digests"])==1 and client.get(FLOW+"/unread").json()["count"]==1
    report=data["digests"][0]
    assert "2040-01-02" in report["report"]
    assert client.get(BASE+"tasks").json()==[]
    assert client.post(FLOW,json={"action":"remove","id":fid,"revision":0}).status_code==409
    client.post(FLOW,json={"action":"read","id":report["id"]})
    assert client.get(FLOW+"/unread").json()["count"]==0
    path=BASE+"agent/runs/"+report["run_id"]
    assert client.get(path).json()["state"]=="review"
    assert client.post(path,json={"action":"approve","revision":1}).is_success
    assert client.get(BASE+"tasks").json()[0]["text"]=="Review 2040-01-02"


def test_plugin_boundary_and_recall(owner):
    client,_=owner
    for op in ("terminal","plugin","approve","mcp","launch"):
        attack={"version":1,"name":"blocked","steps":[{"kind":op,"text":"noop"}]}
        assert client.post(FLOW,json={"action":"install","plugin":attack}).status_code==422
    plugin={"version":1,"name":"Research","steps":[{"kind":"research","text":"{input}"},
            {"kind":"note","text":"Details: {previous}"}]}
    pid=client.post(FLOW,json={"action":"install","plugin":plugin}).json()["plugins"][0]["id"]
    body={"name":"Look up","steps":[{"kind":"plugin","plugin":pid,"text":"seedling"}]}
    fid=client.post(FLOW,json={"action":"save","flow":body}).json()["flows"][0]["id"]
    assert client.post(FLOW,json={"action":"uninstall","id":pid}).status_code==409
    note=client.post(BASE+"knowledge",json={"title":"Garden","body":"Plant seedlings in spring"}).json()
    result=client.post(FLOW,json={"action":"run","id":fid,"revision":1}).json()["digests"][0]
    assert "spring" in result["report"]
    client.post(BASE+"knowledge",json={**note,"body":"Plant in summer"})
    assert not client.post(FLOW,json={"action":"search","query":"seedlings"}).json()
    client.delete(BASE+"knowledge/"+note["id"])
    assert not client.post(FLOW,json={"action":"search","query":"summer"}).json()
    assert client.post(FLOW,json={"action":"run","id":fid,"revision":1,"approved":True}).status_code==422


def test_task_integration_requires_build(owner):
    client,_=owner
    response=client.post(FLOW+"/tasks",json={"csv_text":"TYPE,CONTENT\ntask,\"Review notes, part 1\"\nsection,Ideas"})
    assert response.json()["state"]=="review"
    assert len(response.json()["steps"])==1 and not client.get(BASE+"tasks").json()
    response=client.post(FLOW+"/tasks",json={"csv_text":
        "TYPE,CONTENT,STATUS\ntask,Finished,completed\ntask,Open,open"})
    assert response.is_success
    assert [step["call"]["text"] for step in response.json()["steps"]]==["Open"]
    for text in ["Task\n=FORMULA()", "Task\npassword=sensitive", "Task\n"+"task\n"*13]:
        assert client.post(FLOW+"/tasks",json={"csv_text":text}).is_error


def test_desktop_download_is_limited_to_local_databases(tmp_path):
    settings=Settings(_env_file=None,api_token="test-token"*5,sqlite_path=tmp_path/"wood.sqlite3")
    auth={"Authorization":"Bearer "+"test-token"*5}
    (tmp_path/"api-models.json").write_text('{"providers":{}}')
    (tmp_path/("pip-"+"a"*36+".sqlite3")).write_bytes(b"another profile")
    with TestClient(create_app(settings)) as client:
        assert client.post(BASE+"backup",headers=auth).status_code==403
    with TestClient(create_app(settings,picker=lambda:None)) as client:
        assert client.post(BASE+"backup").status_code==401
        response=client.post(BASE+"backup",headers=auth)
        assert response.is_success and response.headers["content-type"]=="application/zip"
        assert response.headers["cache-control"]=="no-store"
        archive=tmp_path/"local.zip"
        archive.write_bytes(response.content)
        assert recover(tmp_path/"check",archive)==["pip-local.sqlite3","wood.sqlite3"]


def test_offline_tools_do_not_create_proposals(owner):
    client,_=owner
    def tool(message):
        return client.post(BASE+"assistant/offline",json={"message":message}).json()["answer"]
    assert tool("Convert 10 km to m")=="10000 m"
    assert tool("Calculate 15% of 80")=="12"
    assert tool("Days between 2027-01-01 and 2027-01-03")=="2 days"
    assert "Mean: 5" in tool("Statistics: 1, 9")
    assert "3 words" in tool("Word count: one two three")
    assert tool("Summary: "+"A paragraph about trees. "*5).startswith("Key excerpts:")
    assert tool("Add task: make tea") is None
    assert not client.get(BASE+"tasks").json()


def test_backup_restore(owner,tmp_path):
    client,_=owner
    client.post(BASE+"memories",json={"text":"Read about trees"})
    (tmp_path/"api-models.json").write_text("{}")
    archive=tmp_path/"data.zip"
    assert create(tmp_path,archive)==["pip-local.sqlite3","wood.sqlite3"]
    dst=tmp_path/"restored"
    recover(dst,archive,restore=True)
    assert Companion(dst/"pip-local.sqlite3").state()["items"][0]["text"]=="Read about trees"
    with pytest.raises(ValueError):
        recover(dst,archive,restore=True)
    recover(dst,archive,restore=True,replace=True)
    assert len(list(dst.glob("before-restore-*.zip")))==1
    hostile=tmp_path/"unsafe.zip"
    with ZipFile(hostile,"w") as file:
        file.writestr("manifest.json",json.dumps({"version":1,"files":{"../oops":""}}))
        file.writestr("../oops","bad")
    with pytest.raises(ValueError):
        recover(dst,hostile,restore=True,replace=True)
    assert not (tmp_path/"oops").exists()


def test_hosted_boundary(tmp_path):
    config=Settings(_env_file=None,api_token="test-token"*5,sqlite_path=tmp_path/"wood.sqlite3")
    with pytest.raises(RuntimeError):
        Cloud(config,tmp_path)
    origin="https://wood.example"
    config=Settings(_env_file=None,api_token="test-token"*5,sqlite_path=tmp_path/"wood.sqlite3",
        public_origin=origin,supabase_url="https://demo.supabase.co",supabase_publishable_key="sb_publishable_test",
        supabase_owner_id="cafecafe-1111-1111-1111-111111111111")
    assets=tmp_path/"web"
    assets.mkdir()
    (assets/"index.html").write_text("<head></head>")
    with TestClient(Cloud(config,assets),base_url=origin,headers={"X-Wood-Client":"local"}) as client:
        page=client.get("/")
        assert "wood-cloud" in page.text and "test-token" not in page.text
        assert "frame-ancestors 'none'" in page.headers["content-security-policy"]
        assert client.get(BASE+"auth/me").json()["authenticated"] is False
        assert client.get(FLOW).status_code==401
        for path in ("desktop-pet","developer","computer/windows","voice","providers/credentials","../launch"):
            assert client.post(BASE+path,json={},headers={"Origin":origin}).status_code==403
        assert client.patch(BASE+"providers",json={},headers={"Origin":origin}).status_code==403
        assert client.post(FLOW,json={},headers={"Origin":"https://example.net"}).status_code==403
        assert client.get("/",headers={"Host":"attacker.invalid"}).status_code==403
        assert client.get("http://wood.example/").status_code==403
