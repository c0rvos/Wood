"""Device-local calendar, persistent reminder inbox and personal reference notes."""
from datetime import date, datetime, timedelta, timezone
from time import time
from typing import Literal, Self
from uuid import UUID, uuid4, uuid5, NAMESPACE_URL

from fastapi import APIRouter
from icalendar import Calendar, Event
from pydantic import BaseModel, ConfigDict, Field, model_validator
from tzlocal import get_localzone

from backend.model_router import private_text
from backend.providers.models import ModelError

ZONE = get_localzone()


def local(value: str):
    dt = datetime.fromisoformat(value)
    if dt.tzinfo or dt.isoformat(timespec="minutes") != value or not 1900 <= dt.year <= 2200:
        raise ValueError("Use local date and time")
    aware = dt.replace(tzinfo=ZONE)
    if datetime.fromtimestamp(aware.timestamp(), ZONE).replace(tzinfo=None) != dt:
        raise ValueError("Time does not exist in local timezone")
    return aware


class Appointment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=1, max_length=500)
    start: str
    end: str
    all_day: bool = False
    reminder: int | None = Field(default=None, ge=0, le=10080)
    task_id: UUID | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        start, end = local(self.start), local(self.end)
        if end <= start or (self.all_day and (start.hour or start.minute or end.hour or end.minute)):
            raise ValueError("Invalid event interval")
        if private_text(self.title):
            raise ValueError("Secret detected")
        return self


def schedule(db, item: Appointment, allow_overlap=False):
    data = item.model_dump(mode="json")
    if item.task_id and not db.execute("select 1 from tasks where id=?", (str(item.task_id),)).fetchone():
        raise ModelError("task_missing", 409)
    if not item.all_day and not allow_overlap and db.execute(
        "select 1 from calendar where id<>:id and not all_day and start<:end and end>:start", data
    ).fetchone():
        raise ModelError("schedule_conflict", 409)
    alarm = None if item.reminder is None else int(local(item.start).timestamp()) - 60*item.reminder
    db.execute("""insert into calendar(id,title,start,end,all_day,reminder,task_id,alarm)
        values(:id,:title,:start,:end,:all_day,:reminder,:task_id,:alarm)
        on conflict(id) do update set title=:title,start=:start,end=:end,all_day=:all_day,
        reminder=:reminder,task_id=:task_id,alarm=case when start=:start and reminder is :reminder
        then alarm else :alarm end""", {**data, "alarm":alarm})


def task_alarm(due, clock):
    now=datetime.fromtimestamp(time(),ZONE)
    day=due or now.date().isoformat()
    when=local(day+"T"+(clock or "09:00"))
    if not clock and (not due or (day==now.date().isoformat() and when<=now)):
        return int(time())+3600
    return int(when.timestamp())


def agenda(db):
    rows = db.execute("""select calendar.*,coalesce(tasks.done,0) as completed from calendar
        left join tasks on tasks.id=calendar.task_id order by start""")
    return [dict(r) for r in rows]


def reminders(db, *, upcoming=False):
    cutoff=253402300799 if upcoming else int(time())
    rows=[dict(r) for r in db.execute("""select calendar.*,0 as completed from calendar
        left join tasks on tasks.id=calendar.task_id where calendar.alarm<=?
        and coalesce(tasks.done,0)=0""",(cutoff,))]
    for task in db.execute("select id,text,alarm from tasks where done=0 and alarm<=?",(cutoff,)):
        start=datetime.fromtimestamp(task["alarm"],ZONE).replace(tzinfo=None).isoformat(timespec="minutes")
        rows.append(dict(id=task["id"],title=task["text"],alarm=task["alarm"],start=start,kind="task"))
    return sorted(rows,key=lambda r:r["alarm"])


def respond(db, body):
    now=int(time())
    table="tasks" if body.kind=="task" else "calendar"
    db.execute(f"update {table} set alarm=? where id=? and alarm<=?",
               (now+600 if body.action=="snooze" else None, str(body.id), now))
    return reminders(db)


def export_calendar(items):
    cal = Calendar()
    cal.add("prodid", "-//WOOD//Personal Calendar//EN")
    cal.add("version", "2.0")
    for item in items:
        event = Event()
        event.add("uid", item["id"]+"@wood.local")
        event.add("dtstamp", datetime.now(timezone.utc))
        event.add("summary", item["title"])
        for key in ("start","end"):
            dt = local(item[key])
            event.add("dt"+key, dt.date() if item["all_day"] else dt.astimezone(timezone.utc))
        cal.add_component(event)
    return cal.to_ical().decode("utf-8")


def as_local(value):
    if isinstance(value, datetime):
        return (value.astimezone(ZONE) if value.tzinfo else value).replace(tzinfo=None)
    return datetime.combine(value, datetime.min.time())


def parse_calendar(text):
    try:
        calendar = Calendar.from_ical(text)
        entries = calendar.walk("VEVENT")
        if not 1 <= len(entries) <= 1000:
            raise ValueError
    except Exception:
        raise ModelError("invalid_calendar") from None
    for event in entries:
        try:
            if any(k in event for k in ("RRULE","RDATE","RECURRENCE-ID")) or event.get("STATUS")=="CANCELLED":
                yield None
                continue
            raw = event.decoded("dtstart")
            start = as_local(raw)
            all_day = type(raw) is date
            end = as_local(event.decoded("dtend")) if "DTEND" in event else start + (
                event.decoded("duration") if "DURATION" in event else timedelta(minutes=1440 if all_day else 30))
            title = str(event.get("summary","Untitled event"))
            uid = str(event.get("uid") or f"{title}:{start}:{end}")
            identity = UUID(uid[:-11]) if uid.endswith("@wood.local") else uuid5(NAMESPACE_URL, uid)
            yield Appointment(id=identity, title=title, start=start.isoformat(timespec="minutes"),
                              end=end.isoformat(timespec="minutes"), all_day=all_day)
        except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
            yield None


class ImportFile(BaseModel):
    content: str = Field(max_length=750000)


class AlertAction(BaseModel):
    id: UUID
    kind: Literal["task","event"] = "event"
    action: Literal["dismiss", "snooze"]


class Article(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    id: UUID = Field(default_factory=uuid4)
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=30000)
    tags: str = Field(default="", max_length=200)


def personal_routes(memory):
    router = APIRouter(prefix="/api/v1")
    with memory.connect() as db:
        db.executescript("""
            create table if not exists calendar(
              id text primary key,title text not null,start text not null,end text not null,
              all_day integer not null,reminder integer,task_id text,alarm integer);
            create index if not exists calendar_alarm on calendar(alarm);
            create table if not exists knowledge(
              id text primary key,title text not null,body text not null,tags text not null,updated text not null);
        """)

    @router.get("/calendar")
    def events():
        with memory.connect() as db:
            return {"zone":str(ZONE), "events":agenda(db)}

    @router.post("/calendar")
    def save(body: Appointment, overlap: bool = False):
        with memory.connect() as db:
            db.execute("begin immediate")
            schedule(db, body, overlap)
        return body

    @router.delete("/calendar/{eid}")
    def remove(eid: UUID):
        with memory.connect() as db:
            db.execute("delete from calendar where id=?", (str(eid),))
        return {"deleted":True}

    @router.get("/calendar/export")
    def export():
        with memory.connect() as db:
            return {"content":export_calendar(agenda(db))}

    @router.post("/calendar/import")
    def transfer(body: ImportFile):
        entries = list(parse_calendar(body.content))
        added = 0
        with memory.connect() as db:
            db.execute("begin immediate")
            for item in entries:
                if item and not db.execute("select 1 from calendar where id=?", (str(item.id),)).fetchone():
                    schedule(db, item, allow_overlap=True)
                    added += 1
        return {"added":added, "skipped":len(entries)-added}

    @router.get("/notifications")
    def notifications():
        with memory.connect() as db:
            return reminders(db)

    @router.post("/notifications")
    def handle(body: AlertAction):
        with memory.connect() as db:
            return respond(db,body)

    @router.get("/knowledge")
    def articles():
        with memory.connect() as db:
            return [dict(r) for r in db.execute("select * from knowledge order by updated desc")]

    @router.post("/knowledge")
    def write(body: Article):
        if private_text(f"{body.title}\n{body.tags}\n{body.body}"):
            raise ModelError("secret_detected")
        with memory.connect() as db:
            db.execute("""insert into knowledge values(?,?,?,?,?) on conflict(id) do update set
                       title=excluded.title,body=excluded.body,tags=excluded.tags,updated=excluded.updated""",
                       (str(body.id), body.title, body.body, body.tags, datetime.now(timezone.utc).isoformat()))
        return body

    @router.delete("/knowledge/{kid}")
    def delete(kid: UUID):
        with memory.connect() as db:
            db.execute("delete from knowledge where id=?", (str(kid),))
        return {"deleted":True}
    return router
