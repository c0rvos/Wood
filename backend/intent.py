"""Local intent recognition. An inferred write can only create a reviewable proposal."""
import asyncio
from datetime import date, datetime, timedelta
import json
import re
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from pydantic import Field

from backend.agent import Decision, Run, Step, decide, load, persist
from backend.agent.planner import command
from backend.agent.tools import Call, Plan, Strict, Task, execute, put_task
from backend.personal import ZONE
from backend.automation import Operation, Workflow
from backend.model_router import private_text
from backend.providers import models
from backend.providers.models import ModelError
from backend.skills import offline
from backend.wood import safe

MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
DAYS = "monday tuesday wednesday thursday friday saturday sunday".split()
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DAY = re.compile(r"\b(?:day after tomorrow|today|tomorrow|tonight|(?:next )?(?:"+"|".join(DAYS)+
    r")|\d{4}-\d\d?-\d\d?|\d{1,2}(?:st|nd|rd|th)?[ /.-](?:"+MONTH+r"|\d\d?)(?:[ /.-]\d{4}|[ /.-]\d\d)?|"
    +MONTH+r" \d{1,2}(?:st|nd|rd|th)?(?:,? \d{4})?)\b",re.I)
CLOCK = re.compile(r"\b(?:at\s+)?(?:noon|midnight|\d{1,2}(?::\d{2})?\s*[ap]m|\d{1,2}:\d{2}|(?<=at )\d{1,2})\b",re.I)
EVENT = r"appointment|appoitement|appointement|appoitment|meeting|check[- ]?up|interview|dentist|reminder|reservation|call|lunch|dinner|visit|class|workout"
NEGATIVE = re.compile(r"\b(?:don['’]t|do not|never|not|cancel|delete|remove|reschedule|instead|example|pretend|hypothetical|if|suppose)\b|[`<>]",re.I)
CHAT = re.compile(r"^(?:please )?(?:(?:could|would|can) you )?(?:how|why|explain|translate|teach|"
                  r"(?:draft|write|compose|rewrite|summari[sz]e|brainstorm|debug|refactor|analy[sz]e|"
                  r"design|implement|audit|generate|compare|fact check|help me)(?! down\b))\b",re.I)
PANELS = {
    "calendar":"calendar|schedule|appointments|events", "tasks":"tasks|todos|to-do list|task list",
    "today":"day|agenda|today|daily overview", "focus":"focus|focus timer|pomodoro",
    "workflows":"automations?|workflows?|routines?|ai automation", "developer":"code lab|coding workspace|editor|projects|developer workspace",
    "memory":"memories|memory|saved facts", "knowledge":"knowledge|notes|notebook",
    "settings":"settings|preferences", "mode":"models?|model settings|providers",
    "notifications":"reminders|alerts|notifications", "runs":"runs|approvals|pending actions",
    "history":"chat history|past chats", "computer":"computer control|desktop controls",
    "voice":"voice|voice controls", "mobile":"phone sync|phone pairing", "tools":"tools|skills",
    "wood":"wood local|learned answers", "scene":"scenes|backgrounds",
}


class Inquiry(Strict):
    message: str = Field(min_length=1,max_length=8000)
    semantic: bool = True


class TalkRequest(Inquiry):
    previous_question: str = Field(default="",max_length=8000)
    review_id: UUID | None = None


def day_value(value, today):
    value=value.lower()
    if value in ("today","tomorrow","tonight","day after tomorrow"):
        return today+timedelta(days={"tomorrow":1,"day after tomorrow":2}.get(value,0))
    if value.removeprefix("next ") in DAYS:
        weekday=DAYS.index(value.removeprefix("next "))
        return today+timedelta(days=(weekday-today.weekday())%7 or 7)
    parts=re.split(r"[, ./-]+",re.sub(r"(?<=\d)(?:th|st|nd|rd)\b","",value))
    if len(parts[0])==4 and parts[0].isdigit():
        return date(*map(int,parts))
    if parts[0].isalpha():
        parts[0],parts[1]=parts[1],parts[0]
    month=MONTHS.index(parts[1][:3])+1 if parts[1].isalpha() else int(parts[1])
    year=int(parts[2]) if len(parts)>2 else today.year
    result=date(year+2000 if year<100 else year,month,int(parts[0]))
    return result.replace(year=year+1) if len(parts)==2 and result<today else result


def clock_value(text):
    text=text.lower().removeprefix("at ").replace(" ","")
    if text in ("noon","midnight"):
        return "12:00" if text=="noon" else "00:00"
    fmt="%I" if text.endswith("m") else "%H"
    fmt+=(":%M" if ":" in text else "")+("%p" if text.endswith("m") else "")
    return datetime.strptime(text,fmt).strftime("%H:%M")


def clean_title(text):
    text=re.sub(r"\s+"," ",text).strip(" .,?!:")
    text=re.sub(r"^(?:(?:hey |hi )?wood[, ]+|please |(?:can|could|would) you |(?:i |we )(?:want|need|have|would like)(?: you)? (?:to )?|i['’]d like (?:to )?|i['’]ve got |(?:book|schedule|arrange|organize|set up|make|create|add|reserve|plan|put|block|set|give)(?: me)? |(?:an?|my|the) |remind me (?:to |about )?)+","",text,flags=re.I)
    text=re.sub(r"^(?:on|at|for|from|in|to)\s+|(?:\s+(?:on|at|for|from|in|please))+$","",text,flags=re.I)
    return re.sub(r"appoi(?:tement|ntement|tment)","appointment",text.strip(" .,?!:"),flags=re.I)


def appointment(text,today):
    reminder=bool(re.search(r"\bremind(?:er| me)\b",text,re.I))
    day=DAY.search(text)
    if not day:
        if reminder and re.search(r"\bin \d+ (?:min|hour)",text,re.I):
            return command(re.sub(r"^.*?remind me ","remind me ",text,flags=re.I))
        return
    when=day_value(day[0],today)
    rest=text[:day.start()]+" "+text[day.end():]
    duration=re.search(r"\bfor\s+([+-]?\d+(?:\.\d+)?)\s*(minutes?|mins?|hours?|hrs?)\b",rest,re.I)
    malformed=re.search(r"\bfor\s+(?![+-]?\d+(?:\.\d+)?\s*(?:minutes?|mins?|hours?|hrs?)\b)[^\s]+(?:\s+(?:minutes?|mins?|hours?|hrs?))?\s*$",text[day.end():],re.I)
    if malformed and (not reminder or re.match(r"for [+-]?\d",malformed[0],re.I)):
        raise ValueError("Duration must be a positive whole number with a unit")
    minutes=1 if reminder else 30
    if duration:
        if not duration[1].isdigit():
            raise ValueError("Duration must be a positive whole number")
        minutes=int(duration[1])*(60 if duration[2].lower().startswith("h") else 1)
        if not 1 <= minutes <= 1440:
            raise ValueError("Duration must be between 1 and 1440 minutes")
        rest=rest[:duration.start()]+rest[duration.end():]
    clock=CLOCK.search(rest)
    if clock:
        time=clock_value(clock[0])
        rest=rest[:clock.start()]+rest[clock.end():]
    else:
        time="18:00" if day[0].lower()=="tonight" else "09:00"
    title=clean_title(rest) or ("Reminder" if reminder else "Appointment")
    return Call(tool="schedule",text=title,due=f"{when}T{time}",minutes=minutes,at_start=reminder)


# Only direct user instructions can take this path. Never execute a model's
# interpretation, a learned phrase, or part of a multi-action proposal here.
PREFIX=r"^(?:(?:hey )?wood[, ]+|please |(?:can|could|would) you |i (?:want|need) you to )*"
TASK_REQUEST=re.compile(PREFIX+r"(?:(?:add|make|create|set)(?: me)? (?:a )?)?(?:task|to-?do)\b(?: for me)?(?: to)?[: ]+(.+)$",re.I)
EVENT_REQUEST=re.compile(PREFIX+r"(?:schedule|book|arrange|remind me|block (?:out )?time|"
    r"(?:add|create|make|set|put|set up)(?: me)? (?:an? |my |the )?(?:date|event|calendar event|reminder|"+EVENT+r")"
    r"|(?:i want|i need|i would like|i['’]d like) (?:an? )?(?:date|appointment|event|meeting|reminder)"
    r"|(?:add|put) .+ (?:to|on|in) (?:my |the )?calendar)\b",re.I)


FOLLOW_UP=re.compile(PREFIX+r"(?:add|schedule|save) (?:it|that|this)(?: (?:please|now))?",re.I)
REMIND_END=re.compile(r"[, .!]+(?:please )?(?:remind|rememm?ber) me(?: please)?$",re.I)
NEED=r"i (?:nee?d to|have to|must|want to) "
UNCLEAR={"clarify":"What should I add? Include the task or event and when to remind you."}


def single_request(text):
    return (0<len(text)<=1200 and safe(text) and not NEGATIVE.search(text) and not CHAT.search(text)
            and not re.search(r";|\n|\b(?:then|every|daily|weekly|monthly|weekdays?)\b|"
                              r"\band (?:add|create|make|schedule|remind|remember|save|delete)\b",text,re.I))


def reminder_command(text,follow_up):
    """Use only the user's own words, including a reminder requested at the end."""
    ending=REMIND_END.search(text)
    if not ending and not follow_up:
        return text
    subject=text[:ending.start()] if ending else text
    if TASK_REQUEST.fullmatch(subject) or EVENT_REQUEST.match(subject):
        return subject
    # “I have a TP I need to work on it on Sunday, remind me.”
    work=re.fullmatch(r"i have (?:an? |my )?([\w -]{1,80}?)[,. ]+"+NEED+
                      r"(work on|finish|complete|submit|review) it\b(.*)",subject,re.I)
    if work:
        name=work[1]
        if name.islower() and len(name)==2:
            name=name.upper()
        return f"Task: {work[2].capitalize()} {name}{work[3]}"
    if need:=re.fullmatch(NEED+r"(.+)",subject,re.I):
        return "Task: "+need[1]
    if DAY.search(subject) or CLOCK.search(subject):
        if ending:
            return "Remind me to "+re.sub(r"^i have (?:an? )?","",subject,flags=re.I)
        if re.match(r"^(?:i have (?:an? )?)?(?:"+EVENT+r")\b",subject,re.I):
            return "Schedule "+re.sub(r"^i have (?:an? )?","",subject,flags=re.I)
    return ""


def direct_request(memory,text,previous_question=""):
    text=text.strip().rstrip("!?.").strip()
    follow_up=bool(FOLLOW_UP.fullmatch(text))
    if follow_up:
        text=previous_question.strip().rstrip("!?.").strip()
        if not single_request(text) or FOLLOW_UP.fullmatch(text):
            return UNCLEAR
    elif not single_request(text):
        return
    check_existing=follow_up or bool(REMIND_END.search(text))
    text=reminder_command(text,follow_up)
    if not text:
        return UNCLEAR
    if (TASK_REQUEST.fullmatch(text) or EVENT_REQUEST.match(text)) and (
            len(DAY.findall(text))>1 or len(CLOCK.findall(DAY.sub("",text)))>1):
        return {"clarify":"Which single date and time should I use?"}
    now=datetime.now(ZONE)
    today=now.date()
    task=TASK_REQUEST.fullmatch(text)
    listed=re.fullmatch(PREFIX+r"(?:add|put) (.+?) (?:to|on) (?:my )?(?:list|to-do list|task list|tasks)",text,re.I)
    if task or listed:
        title=(task or listed)[1]
        day=DAY.search(title)
        due=day_value(day[0],today) if day else today
        if day:
            title=re.sub(r"\b(?:due|on|by|for)\s*$","",title[:day.start()],flags=re.I)+" "+title[day.end():]
        clock=CLOCK.search(title)
        when=clock_value(clock[0]) if clock else ""
        if not day and when and when<now.strftime("%H:%M"):
            due+=timedelta(days=1)
        if day and day[0].lower()=="tonight" and not when:
            when="18:00"
        if clock:
            title=title[:clock.start()]+" "+title[clock.end():]
        title=re.sub(r"^to ","",re.sub(r"\s+"," ",title).strip(" ,:"),flags=re.I)
        if not title or title.lower() in ("it","this","that"):
            return {"clarify":"What should I put on your task list?"}
        item=Task(id=str(uuid4()),text=title,due=due.isoformat(),remind_time=when)
        with memory.connect() as db:
            if check_existing:
                db.execute("begin immediate")
                if db.execute("""select 1 from tasks where text=? collate nocase and due=? and done=0
                              and (?='' or remind_time=?)""",(item.text,item.due,when,when)).fetchone():
                    return {"answer":f"Already in Tasks: {item.text} · {item.due}."}
            put_task(db,item)
            alarm=db.execute("select alarm from tasks where id=?",(item.id,)).fetchone()[0]
        stamp=datetime.fromtimestamp(alarm,ZONE).strftime("%Y-%m-%d %H:%M")
        return {"answer":f"Added to Tasks: {item.text}. Reminder: {stamp}.","saved":"task"}
    if not EVENT_REQUEST.match(text):
        return UNCLEAR if follow_up else None
    cleaned=re.sub(r"\b(?:to|on|in) (?:my |the )?calendar\b","",text,flags=re.I)
    cleaned=re.sub(r"^(schedule|book|arrange|remind me):\s*",r"\1 ",cleaned,flags=re.I)
    if re.search(r"\breminder\b",text,re.I):
        cleaned=re.sub(r"\b(?:set|add|create|make)(?: me)? (?:a )?reminder(?: to)?\b","remind me to",cleaned,flags=re.I)
    else:
        cleaned=re.sub(r"\b(?:calendar event|event|date)(?: called| titled)?[: ]+", " ",cleaned,count=1,flags=re.I)
    if not DAY.search(cleaned) and CLOCK.search(cleaned):
        when=clock_value(CLOCK.search(cleaned)[0])
        cleaned+=" tomorrow" if when<now.strftime("%H:%M") else " today"
    call=appointment(cleaned,today)
    if not call:
        return {"clarify":"Which day and time should I use?"}
    if re.search(r"\breminder\b",text,re.I):
        call=call.model_copy(update={"at_start":True})
    try:
        with memory.connect() as db:
            db.execute("begin immediate")
            if check_existing and db.execute("select 1 from calendar where title=? collate nocase and start=?",
                                        (call.text,call.due)).fetchone():
                return {"answer":f"Already in Calendar: {call.text} · {call.due.replace('T',' ')}."}
            result=execute(call,db,memory)
    except ModelError as exc:
        if exc.code=="schedule_conflict":
            return {"clarify":"That time overlaps an existing event. Choose another time or save both in Calendar."}
        raise
    return {"answer":f"{call.text} · {call.due.replace('T',' ')}. {result}","saved":"event"}


def recognize(text,today=None):
    """Match the requested action and its arguments independently of word order."""
    today=today or date.today()
    text=text.strip().rstrip("!?.").strip()
    if NEGATIVE.search(text) or CHAT.search(text):
        return
    for panel,terms in PANELS.items():
        if re.fullmatch(r"(?:(?:hey )?wood[, ]+)?(?:please )?(?:(?:can|could|would) you )?"
                r"(?:(?:open|show(?: me)?|take me to|bring up|go to|let me see|i (?:need|want) to see|"
                r"what['’]s (?:on|in)|check|pull up|view|display) )?(?:(?:my|the) )?(?:"+terms+r")(?: please)?",text,re.I):
            return {"panel":panel}
    if re.fullmatch(r"(?:what (?:do i have|have i got) (?:planned|scheduled)(?: for)? today|what['’]s on (?:my plate|today)|how does my day look)",text,re.I):
        return {"panel":"today"}
    if re.fullmatch(r"(?:what (?:do i need|have i got) to do|what['’]s left to do|what are my (?:open )?tasks)",text,re.I):
        return {"panel":"tasks"}
    if m:=re.fullmatch(r"(?:please )?(?:(?:could|can) you )?(?:mark (?:the task )?(.+?) (?:as )?(?:done|complete|finished)|(?:i(?:['’]ve)? (?:just )?(?:finished|completed)|check off|complete (?:my |the )?task)[: ]+(.+))",text,re.I):
        return Call(tool="complete_task",text=m[1] or m[2])
    if re.search(r"\b(?:every (?:day|morning|weekday|evening)|daily|weekdays?)\b",text,re.I) and re.search(
            r"\b(?:automate|show|check|remind|send|review|prepare|summari[sz]e|create|plan|give)\b",text,re.I):
        return {"panel":"workflows","goal":text[:400]}
    if m:=re.fullmatch(r"(?:(?:can|could|would) you )?(?:please )?(write down|jot down|take (?:a )?note(?: of)?|(?:make|save|create) (?:a )?note(?: of)?|save to (?:my )?(?:notes|knowledge)|keep in mind|keep track of|save (?:this )?as a memory|memorize|remember that)[: ]+(.+)",text,re.I):
        return Call(tool="save_note" if re.search(r"down|note|knowledge",m[1],re.I) else "remember",text=m[2])
    task=re.fullmatch(r"(?:please )?(?:(?:can|could|would) you )?(?:(?:add|put) (.+?) (?:to|on) (?:my )?(?:list|to-do list|task list|tasks)|"
        r"(?:i (?:need|have|must|want) to|i must|don't let me forget to|make (?:a )?(?:task|todo)(?: for me)? to|"
        r"add (?:a )?task(?: to)?[: ]+|todo:)\s*(.+))",text,re.I)
    if re.match(r"^(?:what|when|where|who|is|was|did|do|have|am|are|should|tell me)\b",text,re.I):
        return
    if re.search(r"\b(?:"+EVENT+r"|schedule|remind me|block (?:out )?time|meet|book me)\b",text,re.I) or (
            DAY.search(text) and CLOCK.search(DAY.sub("",text)) and len(text)<180):
        call=appointment(text,today)
        if call:
            return call
        if re.search(r"\b(?:appointment|appoitement|meeting|schedule|remind me|book me)\b",text,re.I) and not task:
            return {"clarify":"Which day and time? Add them to your request, for example 14/Mar/27 at 3 pm."}
    if task:
        title=task[1] or task[2]
        day=DAY.search(title)
        if day:
            title=re.sub(r"\s+(?:on|by|due)$","",title[:day.start()].strip(),flags=re.I)+" "+title[day.end():]
        if day or task[1] or not re.match(r"^i want to",text,re.I):
            return Call(tool="add_task",text=title.strip(),due=day_value(day[0],today).isoformat() if day else "")


def learned(memory,text,event=None):
    # Derive text slots from approved examples only. Never replay previous values or dates.
    if not memory.learning_enabled() or NEGATIVE.search(text) or not safe(text):
        return
    with memory.connect() as db:
        rows=db.execute("select payload from agent_runs order by updated_at desc limit 60")
        for row in rows:
            run=Run.model_validate_json(row[0])
            if run.state!="completed" or len(run.steps)!=1 or not run.source.startswith("WOOD intent · "):
                continue
            call=run.steps[0].call
            if event is not None:
                if call.tool=="schedule" and not call.at_start and call.text.casefold()==event.text.casefold():
                    return event.model_copy(update={"due":event.due[:11]+call.due[11:],"minutes":call.minutes})
                continue
            if call.tool not in ("add_task","create_note","save_note","remember") or call.due or not safe(run.goal):
                continue
            i=run.goal.lower().find(call.text.lower())
            if i<0:
                continue
            before,after=run.goal[:i],run.goal[i+len(call.text):]
            if len(before.split())<2 or not before.endswith(" "):
                continue
            match=re.fullmatch(re.escape(before)+r"(.{1,500}?)"+re.escape(after),text,re.I)
            if match:
                return Call(tool=call.tool,text=match[1])


async def local_json(settings,prompt,text,timeout):
    """Never send background classification or workflow drafts off the PC."""
    try:
        async with asyncio.timeout(timeout):
            raw,provider=await models.local_task(settings,prompt,text,192 if timeout<=5 else 384)
            if not private_text(raw):
                parsed=json.loads(raw.strip().removeprefix("```json").removesuffix("```").strip())
                if isinstance(parsed,dict):
                    return parsed,provider
    except (ModelError,TimeoutError,ValueError,RecursionError):
        return


async def infer(settings,text):
    result=await local_json(settings,
        'Classify the user request. Return JSON only. Chat, hypothetical, ambiguous or negated: {}. '
        'Open an app panel: {"panel":"..."} using '+", ".join(PANELS)+
        '. For explicit personal actions: {"steps":[{"tool":"add_task","text":"buy milk"}]}. '
        'Allowed tools: add_task, complete_task (exact title), remember (explicit only), save_note, schedule. '
        'Copy text from the request. For schedule require date and time; due is YYYY-MM-DDTHH:MM. '
        f'Today is {date.today()}. No external bookings. Do not answer the request.',text,5)
    if not result:
        return
    data,_=result
    if isinstance(data.get("panel"),str) and data["panel"] in PANELS:
        return {"panel":data["panel"]}
    try:
        plan=Plan.model_validate(data)
        if all(c.tool in ("add_task","complete_task","remember","save_note","create_note","schedule") for c in plan.steps):
            return plan.steps
    except ValueError:
        return


def proposal(memory,text,calls,source):
    if not memory.learning_enabled() or not safe(text):
        source="Local review"
    else:
        source="WOOD intent · "+source
    run=Run(goal=text,source=source,state="review",steps=[Step(call=c) for c in calls])
    with memory.connect() as db:
        return persist(db,run)


def add_reviewed_item(memory,rid):
    """An explicit follow-up can confirm one unchanged, locally parsed Talk item."""
    with memory.connect() as db:
        db.execute("begin immediate")
        run=load(db,rid)
        if (run.state!="review" or run.revision!=1 or len(run.steps)!=1 or
                run.source not in ("WOOD intent · local","WOOD intent · suggested time","Local review") or
                not single_request(run.goal)):
            return {"clarify":"Check this proposal in Runs before making changes."}
        step=run.steps[0]
        if (step.call.tool not in ("add_task","schedule") or step.state!="pending"
                or recognize(run.goal,datetime.now(ZONE).date())!=step.call):
            return {"clarify":"Check this proposal in Runs before making changes."}
        decide(run,Decision(action="approve",revision=run.revision),db,memory)
        if step.state!="done":
            return {"clarify":step.result}
        when=" · "+step.call.due.replace("T"," ") if step.call.due else ""
        return {"answer":f"{step.call.text}{when}. {step.result}",
                "saved":"task" if step.call.tool=="add_task" else "event"}


def routine(text):
    schedule="weekdays" if re.search(r"\bweekdays?\b",text,re.I) else (
        "daily" if re.search(r"\b(?:daily|every|each|mornings|evenings)\b",text,re.I) else "manual")
    clock=CLOCK.search(text)
    at=clock_value(clock[0]) if clock else ("18:00" if "evening" in text.lower() else "08:00")
    steps=[]
    for pattern,kind in [(r"agenda|calendar|meetings|schedule|brief|day ahead|due","agenda"),
                         (r"focus|prioriti[sz]e|priority|top task|most important|next task","focus")]:
        if re.search(pattern,text,re.I):
            steps.append(Operation(kind=kind))
    if m:=re.search(r"(?:find|search|look up|research) (?:my notes (?:on|about) )?(.+)",text,re.I):
        steps.append(Operation(kind="research",text=m[1]))
    if m:=re.search(r"(?:remind me to|add (?:a )?task(?: to)?|create (?:a )?task(?: to)?) (.+)",text,re.I):
        title=re.split(r" (?:every|each|at \d|daily|on weekdays)",m[1],flags=re.I)[0]
        steps.append(Operation(kind="task",text=title))
    if re.search(r"\b(?:draft|save|write|make) (?:a )?note",text,re.I):
        steps.append(Operation(kind="note",text="{today}\n{previous}" if steps else text))
    if not steps:
        steps=[Operation(kind="planner",text=text[:350])]
    return Workflow(name=text[:90],schedule=schedule,at=at,steps=steps)


def routes(memory,settings):
    router=APIRouter()

    @router.post("/assistant/offline")
    def run_skill(body:Inquiry):
        if private_text(body.message):
            raise ModelError("secret_detected")
        # No model fallback, memory, or action proposals for the offline tools panel.
        return {"answer":offline(body.message)}

    @router.post("/assistant/resolve")
    async def resolve(body:TalkRequest,request:Request):
        text=body.message
        if private_text(text):
            raise ModelError("secret_detected")
        if len(text)>1200 or not safe(text) or NEGATIVE.search(text):
            return {}
        if not re.match(r"summar|tl;dr",text,re.I) and (answer:=offline(text)):
            return {"answer":answer}
        try:
            if await request.is_disconnected():
                return {}
            if body.review_id and FOLLOW_UP.fullmatch(text.strip().rstrip("!?.").strip()):
                return add_reviewed_item(memory,body.review_id)
            if saved:=direct_request(memory,text,body.previous_question):
                return saved
            chunks=re.split(r";\s*|,?\s+(?:and )?then\s+",text,flags=re.I)
            if 1<len(chunks)<=12:
                parts=[recognize(chunk) for chunk in chunks]
                result=parts if all(isinstance(c,Call) for c in parts) else None
                if not result and any(parts):
                    return {"clarify":"I could only identify part of that request. Try one action at a time or use Runs → Plan."}
            else:
                result=recognize(text)
            source="local"
            if isinstance(result,Call) and result.tool=="schedule" and not result.at_start and not CLOCK.search(DAY.sub("",text)) and not re.search(r"tonight|for \d+",text,re.I):
                prior=learned(memory,text,result)
                source="usual time" if prior else "suggested time"
                result=prior or result
            if result is None:
                result=learned(memory,text)
                source="learned phrase"
            if result is None and body.semantic and len(text.split())>=3 and not CHAT.search(text) and not re.match(
                    r"^(?:what|when|where|who|tell me)\b",text,re.I):
                result=await infer(settings,text)
                source="local model"
            if isinstance(result,dict):
                return result
            if result and not await request.is_disconnected():
                calls=result if isinstance(result,list) else [result]
                return {"run":proposal(memory,text,calls,source)}
            return {}
        except (ValueError,OverflowError):
            return {"clarify":"Check the date, time and duration. Try 14/Mar/27 at 15:00 for 30 minutes."}

    @router.post("/workflows/draft")
    async def draft(body:Inquiry):
        text=body.message
        if private_text(text) or len(text)>400:
            raise ModelError("invalid_workflow")
        if body.semantic:
            result=await local_json(settings,'Design a WOOD automation as JSON only: {"name":"Brief","schedule":"weekdays",'
                '"at":"08:00","steps":[{"kind":"agenda"},{"kind":"focus"}]}. '
                'Schedule manual, daily or weekdays. Kinds: agenda, focus, research (search notes), planner, '
                'task, remember, note, schedule. Each except agenda and focus requires text, max 400 chars. '
                'Schedule text: HH:MM Title. Notes can include {previous} or {today}. No external actions. '
                'Use exactly the keys shown. No descriptions or additional fields.',text,20)
            if result:
                data,provider=result
                try:
                    flow=Workflow.model_validate({**data,"enabled":False,"ai_brief":False})
                    if not any(s.plugin for s in flow.steps) and not private_text(flow.name):
                        return {"flow":flow,"source":"Local "+provider.capitalize()}
                except ValueError:
                    pass
        try:
            return {"flow":routine(text),"source":"WOOD Local"}
        except ValueError:
            raise ModelError("invalid_workflow") from None
    return router
