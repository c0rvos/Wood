"""Local chat outputs. Fixed image endpoints; no executable model-generated workflows."""
import asyncio
import base64
from io import BytesIO
import json
import re
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Request, Response
import httpx
from PIL import Image, ImageDraw
from pydantic import Field, StrictBool

from backend import photo, search
from backend.database.contracts import Contract, Exchange
from backend.model_router import private_text
from backend.providers import models
from backend.providers.models import ModelError


SD = "http://127.0.0.1:7860/sdapi/v1"
FLUX = "@cf/black-forest-labs/flux-1-schnell"
XL = "@cf/stabilityai/stable-diffusion-xl-base-1.0"
SIZES = {"square":(768,768),"landscape":(896,576),"portrait":(576,896)}


class Picture(Contract):
    conversation: UUID
    expected: int = Field(ge=0)
    prompt: str = Field(min_length=1,max_length=1800)
    engine: Literal["auto","webui","cloudflare","drawing","photo"] = "auto"
    model: str = Field(default="",max_length=192)
    shape: Literal["square","portrait","landscape"] = "square"
    share: StrictBool = False
    local_only: StrictBool = True


class WebQuery(Contract):
    query: str = Field(min_length=1,max_length=240)


async def fetch(url,body=None,key=None):
    headers={"Authorization":"Bearer "+key} if key else {}
    async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(150,connect=3)) as client:
        async with client.stream("POST" if body else "GET",url,json=body,headers=headers) as res:
            if not res.is_success:
                raise ModelError("image_failed")
            data=bytearray()
            async for chunk in res.aiter_bytes():
                data.extend(chunk)
                if len(data)>16_000_000:
                    raise ModelError("image_failed")
            return bytes(data)


async def checkpoints():
    try:
        async with asyncio.timeout(4):
            rows=json.loads(await fetch(SD+"/sd-models"))
        return [row["title"] for row in rows if isinstance(row,dict) and
                isinstance(row.get("title"),str) and 0<len(row["title"])<=180
                and not private_text(row["title"])][:100]
    except (httpx.HTTPError,TimeoutError,ValueError,TypeError,ModelError):
        return []


def png(data):
    with Image.open(BytesIO(data),formats=["PNG","JPEG","WEBP"]) as source:
        if source.width*source.height>4_194_304:
            raise ModelError("image_failed")
        image=source.convert("RGB")
        image.info.clear()
        out=BytesIO()
        image.save(out,"PNG")
        return out.getvalue()


def draw_scene(raw,size):
    """Rasterize a constrained list of primitives. No URLs, scripts, fonts or SVG."""
    scene=json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
    def color(value):
        if not isinstance(value,str) or not re.fullmatch(r"#?[0-9a-fA-F]{6}",value):
            raise ValueError
        return "#"+value.lstrip("#")
    if not isinstance(scene,dict) or not isinstance(scene.get("shapes"),list):
        raise ValueError
    im=Image.new("RGB",(size[0]*2,size[1]*2),color(scene.get("background")))
    pen=ImageDraw.Draw(im)
    count=0
    for shape in scene["shapes"][:80]:
        if not isinstance(shape,list) or not 6<=len(shape)<=50 or len(shape)%2:
            continue
        kind,fill,*points=shape
        if not all(type(n) in (int,float) and -200<=n<=1200 for n in points):
            continue
        coords=[round(v*im.size[i%2]/1000) for i,v in enumerate(points)]
        if kind=="polygon" and len(coords)>=6:
            pen.polygon(coords,fill=color(fill))
        elif kind in ("ellipse","rect") and len(coords)==4:
            x,y,u,v=coords
            box=(min(x,u),min(y,v),max(x,u),max(y,v))
            (pen.ellipse if kind=="ellipse" else pen.rectangle)(box,fill=color(fill))
        else:
            continue
        count+=1
    if not count:
        raise ValueError
    out=BytesIO()
    im.resize(size,Image.Resampling.LANCZOS).save(out,"PNG")
    return out.getvalue()


async def render(body,settings,request=None):
    size=SIZES[body.shape]
    names=await checkpoints() if body.engine in ("auto","webui") else []
    if body.engine=="photo" or (body.engine=="auto" and not names and photo.installed(settings)):
        data=await photo.generate(settings,body.prompt,body.shape,request)
        return await asyncio.to_thread(png,data),"DreamShaper · local"
    if body.engine=="drawing" or (body.engine=="auto" and not names and
            not re.search(r"\b(?:photo\w*|realistic|lifelike|hyperreal\w*)\b",body.prompt,re.I)):
        raw,engine=await models.local_task(settings,
            'Draw the subject as a bold flat illustration. Return only compact valid JSON with 10 to 24 '
            'layered shapes, back to front. Coordinates from 0 to 1000; top-left is 0,0. '
            'Format: {"background":"#102844","shapes":[["ellipse","#ffe099",200,100,400,300],'
            '["polygon","#336655",0,800,400,200,1000,800],["rect","#001122",0,800,1000,1000]]}. '
            'Use only these three shape types, 6-digit hex colors, numeric coordinates. No text.',
            body.prompt,1200,body.model)
        return await asyncio.to_thread(draw_scene,raw,size),f"{body.model or engine.capitalize()} · illustration"
    if body.engine=="cloudflare":
        if body.local_only or not body.share:
            raise ModelError("private_only")
        if body.model not in (FLUX,XL) or models.pricing("cloudflare",body.model,settings)!="confirmed_free":
            raise ModelError("free_only")
        if not settings.cloudflare_account_id:
            raise ModelError("endpoint_missing")
        url=f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}/ai/run/{body.model}"
        params={"prompt":body.prompt}
        if body.model==XL:
            params.update(width=size[0],height=size[1])
        data=await fetch(url,params,models.credential("cloudflare",settings))
        if body.model==FLUX:
            data=base64.b64decode(json.loads(data)["result"]["image"],validate=True)
        label="Cloudflare · "+body.model.split("/")[-1]
    else:
        if not names:
            raise ModelError("image_offline")
        params={"prompt":body.prompt,"width":size[0],"height":size[1],"steps":22,
                "batch_size":1,"n_iter":1,"save_images":False,"send_images":True,
                "do_not_save_samples":True,"do_not_save_grid":True}
        if body.model:
            if body.model not in names:
                raise ModelError("image_missing")
            params.update(override_settings={"sd_model_checkpoint":body.model},
                          override_settings_restore_afterwards=True)
        result=json.loads(await fetch(SD+"/txt2img",params))
        data=base64.b64decode(result["images"][0],validate=True)
        label="WebUI · "+(body.model or "active checkpoint")
    return await asyncio.to_thread(png,data),label


def routes(settings,store):
    router=APIRouter()
    lock=asyncio.Lock()

    @router.get("/images/models")
    async def available():
        return {"photo":photo.installed(settings),"webui":await checkpoints(),"cloudflare":[m for m in (FLUX,XL) if
                settings.cloudflare_account_id and models.pricing("cloudflare",m,settings)=="confirmed_free"]}

    @router.post("/images")
    async def generate(body:Picture,request:Request) -> Exchange:
        if private_text(body.prompt) or private_text(body.model):
            raise ModelError("secret_detected")
        if lock.locked():
            raise ModelError("image_busy",409)
        async with lock:
            try:
                async with asyncio.timeout(300 if body.engine in ("photo","auto") else 165):
                    data,label=await render(body,settings,request)
            except (httpx.HTTPError,TimeoutError,ValueError,KeyError,IndexError,TypeError,
                    OSError,RecursionError,Image.DecompressionBombError):
                raise ModelError("image_failed",502) from None
            if await request.is_disconnected():
                raise ModelError("image_failed")
            turn=Exchange(turn_id=uuid4(),question=body.prompt,answer="Generated image",
                          provider="image",label=label[:200])
            await asyncio.to_thread(store.append,str(body.conversation),body.expected,
                                    [turn.model_dump(mode="json")],picture=data)
            return turn

    @router.get("/images/{turn_id}")
    def read(turn_id:UUID):
        return Response(store.picture(str(turn_id)),media_type="image/png",headers={"Cache-Control":"no-store"})

    @router.post("/research")
    async def research(body:WebQuery):
        query=re.sub(r"^(?:(?:can|could|would) you )?(?:please )?(?:search(?: the web| the internet| online)?|browse the web|find online|look up|research|google)(?: for)?[: ]+",
                     "",body.query.strip(),flags=re.I)
        checked=search.public_query(query if query.endswith("?") else query+"?")
        if not checked:
            raise ModelError("search_private")
        result=await search.lookup(checked)
        if not result:
            raise ModelError("search_empty")
        return {"answer":result}
    return router
