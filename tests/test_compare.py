"""Parallel Talk must never turn a selected comparison into paid or unselected calls."""
import asyncio
import json

from backend.api.foundation import compare_stream
from backend.database.sqlite import SQLite
from backend.model_router import Comparison
from backend.providers import streaming
from backend.providers.models import ModelError
from tests.test_foundation import client, settings


URL = "/api/v1/chat/compare"
LOCAL = {"provider":"ollama","model":"local-test"}
FIRST = {"provider":"openrouter","model":"one:free"}
SECOND = {"provider":"openrouter","model":"two:free"}


def collect(client,targets,**kwargs):
    body = {"request":{"message":"Compare responses",**kwargs},"targets":targets}
    response = client.post(URL,json=body)
    assert response.is_success
    return [json.loads(line[6:]) for line in response.text.splitlines() if line]


def test_simultaneous_isolated_streams(client,monkeypatch):
    seen = {}

    async def generate(body,*_):
        seen[body.model]=body
        yield body.model
        # A sequential implementation cannot progress past this rendezvous.
        async with asyncio.timeout(2):
            while len(seen)<3:
                await asyncio.sleep(.01)
        if body.model=="two:free":
            raise ModelError("rate_limit")
        yield " complete"

    monkeypatch.setattr(streaming,"generate",generate)
    history = [{"provider":"openrouter","comparison_model":"one:free","question":"Old","answer":"First only"}]
    data = collect(client,[FIRST,SECOND,LOCAL],history=history,memories=["Local note"],
                   memory_for=["ollama"],strategy="auto",web_search=True)
    assert len(seen)==3
    assert seen["one:free"].history[0].answer=="First only"
    assert not seen["two:free"].history and not seen["local-test"].history
    assert not seen["one:free"].memories and seen["local-test"].memories==["Local note"]
    for i,t in enumerate([FIRST,SECOND,LOCAL]):
        events = [e for e in data if e["slot"]==i]
        assert events[0]["model"]==t["model"] and events[1]["text"]==t["model"]
        if i==1:
            assert events[-1]["code"]=="rate_limit"
        else:
            assert events[-2]["text"]==" complete" and events[-1]["type"]=="done"
    assert sorted(r["status"] for r in client.get("/api/v1/usage").json())==["completed","completed","rate_limit"]


def test_comparison_policy(client,settings,monkeypatch):
    settings.manual_billable_models.add("openai/paid")
    async def unexpected(*_):
        raise AssertionError("No provider call expected")
        yield
    monkeypatch.setattr(streaming,"generate",unexpected)
    blocked = [{"provider":"openai","model":"paid"},{"provider":"groq","model":"unknown"}]
    assert [e["code"] for e in collect(client,blocked)]==["free_only","free_only"]
    for flags in ({"local_only":True},{"message":"api_key=example"}):
        assert [e["code"] for e in collect(client,[FIRST,SECOND],**flags)]==["private_only","private_only"]
    limits = [{**t,"context_limit":512} for t in [FIRST,SECOND]]
    assert [e["code"] for e in collect(client,[FIRST,SECOND],candidates=limits)]==["context_limit","context_limit"]
    for targets in ([FIRST],[LOCAL,LOCAL],[FIRST,SECOND,LOCAL,*blocked]):
        assert client.post(URL,json={"request":{"message":"Test"},"targets":targets}).is_client_error


def test_cancel_all_slots(settings,monkeypatch):
    store=SQLite(settings.sqlite_path)
    closed=set()
    async def generate(body,*_):
        try:
            yield "partial"
            await asyncio.Event().wait()
        finally:
            closed.add(body.model)
    monkeypatch.setattr(streaming,"generate",generate)
    async def run():
        body=Comparison(request={"message":"Hi"},targets=[FIRST,SECOND])
        stream=compare_stream(body,settings,store)
        async with asyncio.timeout(3):
            for _ in range(4):
                await anext(stream)
            await stream.aclose()
    asyncio.run(run())
    assert closed=={"one:free","two:free"}
    assert [u["status"] for u in store.usage()]==["cancelled","cancelled"]
