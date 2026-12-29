import httpx
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.config import Settings
from backend.desktop_pet import DesktopPet, activity
from backend.providers.models import MAGNITUDE


def client(tmp_path):
    token="test"*10
    return TestClient(create_app(Settings(_env_file=None,api_token=token,sqlite_path=tmp_path/"db")),
                      headers={"Authorization":"Bearer "+token})


def test_pet_appearance_and_activity(tmp_path):
    with client(tmp_path) as c:
        path="/api/v1/desktop-pet"
        assert c.patch(path,json={"size":9}).status_code==422
        assert c.patch(path,json={"size":True}).status_code==422
        (tmp_path/"pip.json").write_text('{"size":8,"dock":false,"alerts":false,"_v2":true}')
        assert c.get(path).json()["size"]==24
        assert c.get(path).json()["alerts"] is False
        assert c.patch(path,json={"size":32,"alerts":True}).json()["alerts"]
        assert DesktopPet(tmp_path).status()["size"]==32
        assert not (tmp_path/"pip.enabled").exists()
        assert not activity(tmp_path/"pip-local.sqlite3")
        res=c.post("/api/v1/agent/runs",json={"mode":"build","request":{"message":"Add task: learn piano","mode":"local"}})
        assert res.is_success
        assert activity(tmp_path/"pip-local.sqlite3")==("1 to review","runs")


def test_magnitude_protocol_and_guidance(tmp_path,monkeypatch):
    import json
    original=httpx.AsyncClient
    requests=[]
    def send(req):
        assert "authorization" not in req.headers
        if str(req.url)==MAGNITUDE+"/models":
            return httpx.Response(200,json={"data":[{"id":"small"},{"id":"remote","remote":True}]})
        assert str(req.url)==MAGNITUDE+"/chat/completions"
        requests.append(json.loads(req.content))
        return httpx.Response(200,text='data: {"choices":[{"delta":{"content":"OK"}}]}\n\ndata: [DONE]\n\n')
    with client(tmp_path) as c:
        monkeypatch.setattr(httpx,"AsyncClient",lambda **kw:original(**kw,transport=httpx.MockTransport(send)))
        assert c.post("/api/v1/models",json={"provider":"magnitude"}).json()["models"]==["small"]
        body={"mode":"magnitude","model":"small","local_only":True,"message":"test",
              "guidance":["plain","brief","direct","critical"],"memories":["secret fact"]}
        result=c.post("/api/v1/chat",json=body).json()
        assert result["reply"]=="OK" and result["selection"]["pricing"]=="local"
        assert requests[0]["stream"] is True
        prompt=requests[0]["messages"][0]["content"]
        assert "Check assumptions" in prompt and "three short sentences" in prompt and "secret fact" not in prompt
        assert c.post("/api/v1/chat",json={**body,"model":"remote"}).json()["error"]=="magnitude_missing"
        assert len(requests)==1
