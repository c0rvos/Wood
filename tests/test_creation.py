import base64
from io import BytesIO
import json
from uuid import uuid4

from PIL import Image, PngImagePlugin
from backend import creation, search
from tests.test_foundation import client, settings

URL="/api/v1/images"


def picture(**extra):
    return {"conversation":str(uuid4()),"expected":0,"prompt":"Create a photo of a pine forest",**extra}


def sample():
    buf=BytesIO()
    metadata=PngImagePlugin.PngInfo()
    metadata.add_text("parameters","prompt metadata")
    Image.new("RGB",(128,128),"#ffaacc").save(buf,"PNG",pnginfo=metadata)
    return base64.b64encode(buf.getvalue()).decode()


def test_checkpoint_local_history_and_delete(client,monkeypatch):
    async def respond(url,body=None,key=None):
        assert url.startswith(creation.SD) and not key
        if not body:
            return b'[{"title":"forest.safetensors"}]'
        assert body["override_settings"]=={"sd_model_checkpoint":"forest.safetensors"}
        assert body["do_not_save_samples"] and body["width"]>body["height"]
        return json.dumps({"images":[sample()]}).encode()
    monkeypatch.setattr(creation,"fetch",respond)
    body=picture(shape="landscape",engine="webui",model="forest.safetensors")
    assert client.get(URL+"/models").json()["webui"]==[body["model"]]
    assert client.post(URL,json={**body,"model":"another"}).json()["error"]=="image_missing"
    reply=client.post(URL,json=body).json()
    path=URL+"/"+reply["turn_id"]
    stored=client.get(path)
    assert stored.headers["cache-control"]=="no-store"
    assert "parameters" not in Image.open(BytesIO(stored.content)).info
    cid="/api/v1/conversations/"+body["conversation"]
    assert client.get(cid+"/messages").json()==[reply] and reply["answer"]=="Generated image"
    assert client.post(URL,json=body).status_code==409
    assert client.delete(cid+"?revision=1").is_success
    assert client.get(path).status_code==404


def test_hosted_image_consent_and_price(client,settings,monkeypatch):
    calls=[]
    async def respond(url,body,key):
        calls.append(body)
        assert url.endswith(creation.FLUX) and key
        return json.dumps({"result":{"image":sample()}}).encode()
    monkeypatch.setattr(creation,"fetch",respond)
    settings.cloudflare_account_id="a"*32
    body=picture(engine="cloudflare",model=creation.FLUX,local_only=False,share=True)
    assert client.post(URL,json=body).json()["error"]=="free_only"
    settings.free_models.add("cloudflare/"+creation.FLUX)
    for extra in [{"share":False},{"local_only":True},{"prompt":"password=demo1234"},{"engine":"custom"}]:
        assert not client.post(URL,json={**body,**extra}).is_success
    assert not calls
    assert client.post(URL,json=body).is_success
    assert calls==[{"prompt":body["prompt"]}]


def test_illustration_without_webui(client,monkeypatch):
    async def empty():
        return []
    async def scene(*args):
        return '{"background":"#aabbcc","shapes":[["ellipse","#ffffcc",100,100,200,200]]}',"magnitude"
    monkeypatch.setattr(creation,"checkpoints",empty)
    monkeypatch.setattr(creation.models,"local_task",scene)
    assert client.post(URL,json=picture()).json()["error"]=="image_offline"
    result=client.post(URL,json=picture(prompt="Draw the sun",shape="portrait")).json()
    assert "illustration" in result["label"]
    assert Image.open(BytesIO(client.get(URL+"/"+result["turn_id"]).content)).size==(576,896)
    async def invalid(*args):
        return '<svg onload="ignore()">',"ollama"
    monkeypatch.setattr(creation.models,"local_task",invalid)
    assert client.post(URL,json=picture(engine="drawing")).json()["error"]=="image_failed"


def test_auto_uses_installed_photo_engine_and_saves_png(client, monkeypatch):
    async def empty():
        return []

    async def local_photo(settings, prompt, shape, request):
        assert "pine forest" in prompt and shape == "landscape"
        return base64.b64decode(sample())

    monkeypatch.setattr(creation, "checkpoints", empty)
    monkeypatch.setattr(creation.photo, "installed", lambda settings: True)
    monkeypatch.setattr(creation.photo, "generate", local_photo)
    assert client.get(URL+"/models").json()["photo"]
    reply = client.post(URL, json=picture(shape="landscape")).json()
    assert reply["label"] == "DreamShaper · local"
    stored = client.get(URL+"/"+reply["turn_id"])
    assert stored.headers["content-type"] == "image/png"
    assert not Image.open(BytesIO(stored.content)).info


def test_illustration_explicit_model_is_local_only(client,monkeypatch):
    calls=[]
    async def installed(provider,_):
        assert provider=="magnitude"
        return ["other","test:model"]
    async def generate(body,_):
        calls.append((body.mode,body.model))
        return '{"background":"#001122","shapes":[["rect","#ff0000",20,30,40,50]]}'
    monkeypatch.setattr(creation.models,"list_models",installed)
    monkeypatch.setattr(creation.models,"complete",generate)
    for model in ("openrouter/remote:free","magnitude/missing"):
        assert not client.post(URL,json=picture(engine="drawing",model=model)).is_success
    assert client.post(URL,json=picture(engine="drawing",model="magnitude/test:model")).is_success
    assert calls==[("magnitude","test:model")]


def test_manual_search_is_public_only(client,monkeypatch):
    seen=[]
    async def lookup(q):
        seen.append(q)
        return "Public excerpt"
    monkeypatch.setattr(search,"lookup",lookup)
    for query in ("my bank account","private notes","uploaded attachment","password=secret123","joe@example.org"):
        assert client.post("/api/v1/research",json={"query":query}).json()["error"]=="search_private"
    assert client.post("/api/v1/research",json={"query":"Search the web for pine trees"}).json()["answer"]=="Public excerpt"
    assert seen==["pine trees?"]


def test_automatic_job_cannot_use_billable_override(client,settings):
    settings.manual_billable_models.add("groq/demo")
    response=client.post("/api/v1/routing/preview",json={
        "mode":"groq","model":"demo","message":"Write code","job_model":True})
    assert response.json()["error"]=="free_only"
