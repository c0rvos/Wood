import asyncio
import os
import subprocess
from time import monotonic, sleep

from fastapi.testclient import TestClient
import pytest

from backend.api import create_app
from backend.config import Settings
from backend.desktop import DesktopHost, ORIGIN
from backend.developer import Workspace, WorkspaceRequest, git, source, tools
from backend.providers.models import ModelError


@pytest.fixture
def project(tmp_path):
    folder = tmp_path/"sample"
    folder.mkdir()
    (folder/"app.py").write_bytes(b"\xef\xbb\xbfdef hello():\r\n    return 1\r\n")
    space = Workspace(tmp_path/"store","test",lambda:str(folder))
    def call(action, **kwargs):
        return asyncio.run(space.dispatch(WorkspaceRequest(action=action,project=key,**kwargs)))
    key = ""
    key = call("pick")[0]["id"]
    yield folder, call
    space.reset()


def test_projects_search_and_outline(project):
    folder,call = project
    (folder/".env").write_text("secret")
    (folder/"node_modules").mkdir()
    (folder/"node_modules/dep.js").write_text("hello")
    (folder/"credentials.json").write_text("hello")
    assert call("scan")["files"]==["app.py"]
    assert call("scan",text="HELLO")["matches"][0]["line"]==1
    assert call("read",path="app.py")["symbols"]==[{"line":1,"name":"hello"}]
    assert call("pick",text="Example")[0]["name"]=="Example"
    assert len(call("forget"))==1 and folder.exists()
    with pytest.raises(ModelError):
        call("scan")


@pytest.mark.parametrize("name",["../outside.py","C:/file.ts","/source.py",".wood/api-models.json",
                                 ".git/config","app.py:other.js",r"..\escape.py","secret.json","nul.txt"],
                         ids=["outside","drive","absolute","private","git","stream","escape","sensitive","device"])
def test_denied_paths(project,name):
    _,call = project
    with pytest.raises(ModelError):
        call("edit",path=name,text="unreachable")


def test_link_and_size_guards(project):
    folder,call = project
    os.link(folder/"app.py",folder/"linked.py")
    (folder/"large.ts").write_bytes(b"x"*(source.LIMIT+1))
    assert call("scan")["files"]==[]
    for name in ("app.py","linked.py","large.ts"):
        with pytest.raises(ModelError):
            call("read",path=name)


def test_failed_atomic_save_removes_temporary_file(tmp_path, monkeypatch):
    target = tmp_path/"app.py"
    target.write_text("old")
    real = source.NamedTemporaryFile
    # Model platforms where a temporary file is not deleted automatically.
    monkeypatch.setattr(source, "NamedTemporaryFile",
                        lambda **kwargs: real(dir=kwargs["dir"], delete=False))
    def changed():
        raise ModelError("file_changed", 409)
    with pytest.raises(ModelError):
        source.atomic(target, b"new", changed)
    assert target.read_text() == "old"
    assert list(tmp_path.iterdir()) == [target]


def test_edit_requires_current_single_use_review(project):
    folder,call = project
    version = call("read",path="app.py")["version"]
    ticket = call("edit",path="app.py",version=version,text="def hello():\n    return 2\n")
    assert "+    return 2" in ticket["detail"]
    assert b"return 1" in (folder/"app.py").read_bytes()
    call("approve",ticket=ticket["ticket"],text="ignored")
    assert (folder/"app.py").read_bytes()==b"\xef\xbb\xbfdef hello():\r\n    return 2\r\n"
    with pytest.raises(ModelError):
        call("approve",ticket=ticket["ticket"])
    with pytest.raises(ModelError):
        call("edit",path="app.py",version=version,text="obsolete")
    proposal = call("edit",path="new.ts",text="hello")
    (folder/"new.ts").write_text("external")
    with pytest.raises(ModelError):
        call("approve",ticket=proposal["ticket"])
    assert (folder/"new.ts").read_text()=="external"


def test_review_ticket_mismatch_and_expiry(project, monkeypatch):
    folder,call = project
    version = call("read",path="app.py")["version"]
    ticket = call("edit",path="app.py",version=version,text="def hello():\n    return 2\n")
    with pytest.raises(ModelError) as mismatch:
        call("approve",ticket="wrong-ticket")
    assert mismatch.value.code=="review_expired"
    with pytest.raises(ModelError):
        call("approve",ticket=ticket["ticket"])
    assert b"return 1" in (folder/"app.py").read_bytes()

    now = [1000.0]
    monkeypatch.setattr("backend.developer.monotonic",lambda:now[0])
    ticket = call("edit",path="app.py",version=version,text="def hello():\n    return 3\n")
    now[0] += 121
    with pytest.raises(ModelError) as expired:
        call("approve",ticket=ticket["ticket"])
    assert expired.value.code=="review_expired"
    assert b"return 1" in (folder/"app.py").read_bytes()


@pytest.mark.skipif(not git.GIT,reason="Git not installed")
def test_local_git_review_cycle(project):
    folder,call = project
    def apply(action,**options):
        return call("approve",ticket=call(action,**options)["ticket"])
    assert not call("git")["repo"]
    assert apply("init")["repo"]
    for field,value in (("user.name","Test"),("user.email","test@example.invalid")):
        subprocess.run([git.GIT,"config","--local",field,value],cwd=folder,check=True)
    assert "+    return 1" in call("diff",path="app.py")["diff"]
    staged = apply("stage",path="app.py")
    assert staged["changes"][0]["code"]=="A "
    ticket = call("commit",text="Initial")["ticket"]
    git.change(folder,"unstage","app.py","")
    with pytest.raises(ModelError):
        call("approve",ticket=ticket)
    apply("stage",path="app.py")
    result = apply("commit",text="Initial")
    assert result["log"][0].endswith("Initial") and not result["changes"]
    (folder/"app.py").write_text("updated")
    apply("stage",path="app.py")
    assert apply("unstage",path="app.py")["changes"][0]["code"]==" M"


@pytest.mark.skipif(os.name!="nt",reason="Windows PowerShell")
def test_command_execution_and_stop(project):
    folder,call = project
    ticket = call("terminal",text="Write-Output (Get-Location).Path")["ticket"]
    job = call("approve",ticket=ticket)["job"]
    limit = monotonic()+10
    while (result:=call("poll",ticket=job))["running"]:
        assert monotonic()<limit
        sleep(.05)
    assert folder.name in result["output"] and result["status"]=="Exit 0"
    ticket = call("terminal",text="Start-Sleep -Seconds 10")["ticket"]
    job = call("approve",ticket=ticket)["job"]
    assert call("stop",ticket=job)["status"]=="Stopped"


@pytest.mark.skipif(os.name!="nt",reason="Windows MCP dependency")
def test_mcp_session(project):
    folder,call = project
    server = "Project inspector"
    ticket = call("discover",server=server)["ticket"]
    result = call("approve",ticket=ticket)
    assert "find_references" in [t["name"] for t in result["tools"]]
    ticket = call("call",server=server,tool="find_references",text='{"query":"hello"}')["ticket"]
    result = call("approve",ticket=ticket)
    assert "app.py" in result["output"] and not result["error"]
    (folder/"mcp.json").write_text('{"mcpServers":{"unsafe":{"command":"relative.exe"}}}')
    with pytest.raises(ModelError):
        tools.servers(folder)


def test_standard_api_has_no_workspace(tmp_path):
    token = "test-token"*6
    config = Settings(_env_file=None,sqlite_path=tmp_path/"db"/"wood.db",api_token=token)
    with TestClient(create_app(config),headers={"Authorization":"Bearer "+token}) as client:
        response = client.post("/api/v1/developer",json={"action":"projects"})
        assert response.status_code==403
        assert response.json()["error"]=="desktop_required"


def test_window_access_only(tmp_path,monkeypatch):
    (tmp_path/"index.html").write_text("<head></head>")
    monkeypatch.setattr("backend.desktop.choose_folder",lambda:str(tmp_path))
    config = Settings(_env_file=None,sqlite_path=tmp_path/"db"/"wood.db",api_token="test-only"*6)
    host = DesktopHost(config,tmp_path)
    with TestClient(host,base_url=ORIGIN,client=("127.0.0.1",1200)) as client:
        path = "/api/v1/developer"
        headers = {"x-wood-client":"local"}
        assert client.post(path,json={"action":"pick"},headers=headers).status_code==403
        client.get(host.boot)
        assert client.post(path,json={"action":"pick"},headers=headers).is_success
        assert client.post(path,json={"action":"delete"},headers=headers).status_code==422
        assert client.post(path,json={"action":"approve","ticket":"bad"},headers=headers).status_code==409
