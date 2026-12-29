"""Offline tests for action boundaries, learning, and supervised inference."""
import asyncio
from datetime import date
import json

import pytest

from backend import intent, model_router
from backend.providers import streaming
from backend.providers.models import ModelError
from backend.skills import offline
from tests.test_foundation import client, settings

BASE="/api/v1/"


def resolve(client,message,semantic=False,**context):
    res=client.post(BASE+"assistant/resolve",json={"message":message,"semantic":semantic,**context})
    assert res.is_success,res.text
    return res.json()


def approve(client,run,action="approve"):
    return client.post(BASE+"agent/runs/"+run["id"],json={"revision":run["revision"],"action":action})


def test_calendar_language_and_feedback(client):
    run=resolve(client,"I want an appoitement at 15/Mar/27 at 3:30 pm for 45 minutes")["run"]
    assert run["steps"][0]["call"]["due"]=="2027-03-15T15:30"
    assert client.get(BASE+"calendar").json()["events"]==[]
    assert approve(client,run).json()["state"]=="completed"
    assert approve(client,run).status_code==409
    assert client.get(BASE+"calendar").json()["events"][0]["end"]=="2027-03-15T16:15"
    next_run=resolve(client,"I have an appointment on 17 March 2027")["run"]
    assert "usual time" in next_run["source"]
    assert next_run["steps"][0]["call"]["due"]=="2027-03-17T15:30"
    client.patch(BASE+"memories",json={"learning":False})
    assert resolve(client,"I have an appointment 18/03/27")["run"]["steps"][0]["call"]["due"]=="2027-03-18T09:00"
    assert "clarify" in resolve(client,"Book me an appointment")
    assert "clarify" in resolve(client,"I need a meeting on 31/Feb/27")
    assert resolve(client,"Do not schedule an appointment tomorrow")=={}
    assert resolve(client,"How do I schedule a meeting tomorrow?")=={}
    assert resolve(client,"Would you draft a meeting invitation for Friday?",True)=={}
    assert resolve(client,"Could you take me to my calendar?")=={"panel":"calendar"}
    assert client.post(BASE+"assistant/resolve",json={"message":"Save a note: password=secret123"}).status_code==400


@pytest.mark.parametrize("message", [
    "Schedule reading tomorrow at 19:00 for -1 minutes",
    "Schedule reading tomorrow at 19:00 for 1.5 minutes",
    "Schedule reading tomorrow at 19:00 for abc",
    "Schedule reading tomorrow at 19:00 for 30",
])
def test_malformed_durations_require_clarification(client, message):
    assert "clarify" in resolve(client, message)
    assert client.get(BASE+"agent/runs").json() == []


def test_duration_word_can_remain_in_event_title(client):
    assert resolve(client,"Schedule reading for ABC tomorrow at 19:00")["saved"]=="event"
    event,=client.get(BASE+"calendar").json()["events"]
    assert event["title"]=="reading for ABC"
    assert event["end"].endswith("19:30") and event["reminder"]==10
    assert "clarify" in resolve(client,"Schedule dinner tomorrow at 19:15")
    assert not client.get(BASE+"agent/runs").json()


def test_explicit_task_and_calendar_commands(client):
    assert resolve(client,"Make a task to email Sam tomorrow at 2 pm")["saved"]=="task"
    task,=client.get(BASE+"tasks").json()
    assert task["remind_time"]=="14:00" and task["text"]=="email Sam"
    assert resolve(client,"Please add a date for lunch on 2030-01-01 at noon")["saved"]=="event"
    assert resolve(client,"Remind me to check the oven in 15 minutes")["saved"]=="event"
    assert resolve(client,"Set a reminder tomorrow at 8 am for coffee")["saved"]=="event"
    assert {e["title"]:e["reminder"] for e in client.get(BASE+"calendar").json()["events"]}=={
        "lunch":10,"check the oven":0,"coffee":0}
    assert "clarify" in resolve(client,"Add a date for lunch")
    assert not client.get(BASE+"agent/runs").json()


@pytest.mark.parametrize("previous", [True,False])
def test_trailing_reminder_and_add_it(client,previous):
    text="i have a tp i ned to work on it on sunday rememmber me"
    result=resolve(client,"add it",previous_question=text) if previous else resolve(client,text)
    assert result["saved"]=="task"
    assert "Already in Tasks" in resolve(client,"Please add it!",previous_question=text)["answer"]
    task,=client.get(BASE+"tasks").json()
    assert task["text"]=="Work on TP" and date.fromisoformat(task["due"]).weekday()==6
    assert not client.get(BASE+"agent/runs").json()
    assert resolve(client,"I need to email Alex tomorrow at 2pm, remind me.")["saved"]=="task"
    assert any(t["text"]=="email Alex" and t["remind_time"]=="14:00" for t in client.get(BASE+"tasks").json())


def test_add_it_uses_one_unambiguous_user_message(client):
    for previous in ("","add it","Don't schedule lunch on Friday","Explain my calendar",
                     "I need to buy tea on Friday and Saturday","Make a task to run; then save a note: milk"):
        assert "clarify" in resolve(client,"add it",previous_question=previous)
    assert not client.get(BASE+"tasks").json()
    assert not client.get(BASE+"calendar").json()["events"]
    previous="I have a meeting tomorrow at 1pm"
    assert resolve(client,"Add that",previous_question=previous)["saved"]=="event"
    assert "Already in Calendar" in resolve(client,"add it",previous_question=previous)["answer"]
    event,=client.get(BASE+"calendar").json()["events"]
    assert event["title"]=="meeting" and event["start"].endswith("T13:00")


def test_add_it_confirms_only_one_unmodified_talk_task_or_event(client):
    run=resolve(client,"I need to buy tea tomorrow")["run"]
    assert resolve(client,"add it",review_id=run["id"])["saved"]=="task"
    assert "clarify" in resolve(client,"add it",review_id=run["id"])
    assert approve(client,run).status_code==409
    task,=client.get(BASE+"tasks").json()
    assert task["text"]=="buy tea"
    run=resolve(client,"Jot down a note about tea")["run"]
    assert "clarify" in resolve(client,"add it",review_id=run["id"])
    assert not client.get(BASE+"knowledge").json()


def test_multiple_actions_and_knowledge(client):
    run=resolve(client,"I need to buy tea tomorrow; jot down milk costs 3")["run"]
    assert [s["call"]["tool"] for s in run["steps"]]==["add_task","save_note"]
    assert not client.get(BASE+"knowledge").json()
    assert approve(client,run,"approve_all").json()["state"]=="completed"
    assert client.get(BASE+"knowledge").json()[0]["body"]=="milk costs 3"
    task=resolve(client,"I finished buy tea")["run"]
    assert approve(client,task).json()["state"]=="completed"
    assert client.get(BASE+"tasks").json()[0]["done"]
    assert intent.recognize("Lunch with Lee tomorrow at noon",date(2027,1,31)).due=="2027-02-01T12:00"


def test_semantic_actions_are_constrained_and_learned(client,monkeypatch):
    async def output(*_):
        return {"steps":[{"tool":"add_task","text":"test app"}]},"ollama"
    monkeypatch.setattr(intent,"local_json",output)
    run=resolve(client,"On my radar test app",True)["run"]
    assert not client.get(BASE+"tasks").json()
    approve(client,run)
    learned=resolve(client,"On my radar review sprint")["run"]
    assert learned["steps"][0]["call"]["text"]=="review sprint" and "learned" in learned["source"]
    async def unsafe(*_):
        return {"steps":[{"tool":"shell","text":"invalid"}]},"ollama"
    monkeypatch.setattr(intent,"local_json",unsafe)
    assert not resolve(client,"Please execute a program",True)
    assert not resolve(client,"On my radar do not save this",True)


def test_automation_draft_starts_paused(client,monkeypatch):
    goal="Every weekday at 8:15 am, show my agenda and pick my top task"
    assert resolve(client,goal)["panel"]=="workflows"
    url=BASE+"workflows/draft"
    flow=client.post(url,json={"message":goal,"semantic":False}).json()["flow"]
    assert flow["at"]=="08:15" and flow["schedule"]=="weekdays" and not flow["enabled"]
    assert [s["kind"] for s in flow["steps"]]==["agenda","focus"]
    async def draft(*_):
        return {**flow,"enabled":True,"ai_brief":True},"ollama"
    monkeypatch.setattr(intent,"local_json",draft)
    reply=client.post(url,json={"message":goal}).json()
    assert reply["source"]=="Local Ollama" and not reply["flow"]["enabled"] and not reply["flow"]["ai_brief"]
    assert not client.get(BASE+"workflows").json()["flows"]


def test_automation_ai_report_is_read_only(client,monkeypatch):
    async def installed(mode,_):
        assert mode=="ollama"
        return ["embedding","coder"]
    async def brief(body,_):
        assert body.model=="coder" and "Focus" in body.message and "Private note" not in body.message
        return "Start with a walk."
    monkeypatch.setattr(intent.models,"list_models",installed)
    monkeypatch.setattr(intent.models,"complete",brief)
    url=BASE+"workflows"
    flow={"name":"Priorities","ai_brief":True,"steps":[{"kind":"focus"},{"kind":"note","text":"Private note"}]}
    saved=client.post(url,json={"action":"save","flow":flow}).json()["flows"][0]
    report=client.post(url,json={"action":"run","id":saved["id"],"revision":1}).json()["digests"][0]
    assert report["report"].endswith("AI brief · Start with a walk.")
    run=client.get(BASE+"agent/runs/"+report["run_id"]).json()
    assert run["state"]=="review" and len(run["steps"])==1 and run["steps"][0]["call"]["text"]=="Private note"


def test_magnitude_local_draft_when_ollama_unavailable(client,monkeypatch):
    async def installed(provider,_):
        if provider=="ollama":
            raise ModelError("ollama_offline")
        assert provider=="magnitude"
        return ["embed","coder"]
    async def complete(req,settings):
        url,key,payload=await intent.models.prepare(req,settings,stream=False)
        assert url.startswith(intent.models.MAGNITUDE) and not key and payload["model"]=="coder"
        assert not payload["chat_template_kwargs"]["enable_thinking"]
        assert len(payload["messages"])==2 and "Design a WOOD automation" in payload["messages"][0]["content"]
        return '{"name":"Day","steps":[{"kind":"agenda"}]}'
    monkeypatch.setattr(intent.models,"list_models",installed)
    monkeypatch.setattr(intent.models,"complete",complete)
    r=client.post(BASE+"workflows/draft",json={"message":"Show my agenda"}).json()
    assert r["source"]=="Local Magnitude" and not r["flow"]["enabled"]


@pytest.mark.parametrize("message,value",[("15% of 80","12"),("2 kg in g","2000 g"),("7 / 0","Cannot divide by zero."),
    ("Statistics: 1,2,3,8","Count: 4 · Total: 14 · Mean: 3.5 · Median: 2.5"),("days between 2028-02-28 and 2028-03-01","2 days")])
def test_skills(message,value):
    assert offline(message)==value


def team(client,**kwargs):
    body={"message":"Audit this code","strategy":"auto","candidates":[
        {"provider":"openrouter","model":"alpha:free"},{"provider":"openrouter","model":"beta:free"},
        {"provider":"openrouter","model":"paid"}],**kwargs}
    res=client.post(BASE+"chat/team",json=body)
    return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]


def test_supervisor_selects_concurrent_specialists_and_synthesizes(client,monkeypatch):
    seen=[]
    async def generate(body,*_):
        seen.append(body.model)
        assert not body.history and not body.memories and "paid" not in body.instructions
        if "Choose two" in body.instructions:
            yield '{"workers":[2,1]}'
        elif "Resolve conflicting" in body.instructions:
            assert "alpha:free review" in body.message and "beta:free review" in body.message
            yield "Combined answer"
        else:
            async with asyncio.timeout(2):
                while len(seen)<3:
                    await asyncio.sleep(.005)
            yield body.model+" review"
    monkeypatch.setattr(streaming,"generate",generate)
    result=team(client,history=[{"provider":"ollama","question":"x","answer":"personal"}],
                memory_for=["ollama"],memories=["private note"])
    assert seen[0]==seen[-1]=="local-test" and sorted(seen[1:3])==["alpha:free","beta:free"]
    assert result[-2]["text"]=="Combined answer" and result[-1]["type"]=="done"
    assert len(client.get(BASE+"usage").json())==4


def test_supervisor_no_paid_or_private_leaks(client,monkeypatch):
    seen=[]
    async def generate(body,*_):
        seen.append(body.model)
        yield "Solo"
    monkeypatch.setattr(streaming,"generate",generate)
    assert team(client,local_only=True)[-2]["text"]=="Solo"
    assert team(client,message="Hello")[-2]["text"]=="Solo"
    assert seen==["local-test","local-test"]
    assert team(client,message="Debug password=secret123")[0]["code"]=="secret_detected"


def test_supervisor_malformed_selection_and_failure(client,monkeypatch):
    async def installed(*_):
        return ["one","two"]
    async def generate(body,*_):
        assert body.mode=="ollama"
        if "Choose two" in body.instructions:
            yield '{"workers":[-1,99]}'
        elif body.model=="two" or "Resolve conflicting" in body.instructions:
            raise ModelError("rate_limit")
        else:
            yield "Single surviving draft"
    monkeypatch.setattr(model_router,"list_models",installed)
    monkeypatch.setattr(streaming,"generate",generate)
    result=team(client,local_only=True)
    assert result[-2]["text"]=="Single surviving draft" and "unavailable" in result[-3]["reason"]
