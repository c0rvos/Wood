"""Closed set of local tool calls. Inputs are data, never executable code."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import operator
import re
from typing import Literal, Self
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.model_router import private_text
from backend.providers.models import ModelError
from backend.personal import Appointment, local, schedule, task_alarm

NUMBER = r"(-?\d{1,16}(?:\.\d{1,12})?)"
EXPRESSION = re.compile(NUMBER + r"\s*([+*/-])\s*" + NUMBER)
OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul, "/": operator.truediv}


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Call(Strict):
    tool: Literal["add_task", "complete_task", "list_tasks", "remember", "calculate", "create_note", "save_note", "schedule"]
    text: str = Field(default="", max_length=6000)
    due: str = ""
    minutes: int | None = Field(default=None, ge=1, le=1440)
    at_start: bool | None = None

    @model_validator(mode="after")
    def validate_arguments(self) -> Self:
        if private_text(self.text):
            raise ValueError("Credentials are not allowed")
        if self.tool == "schedule":
            local(self.due)
        elif self.at_start is not None or self.minutes is not None or (self.due and (self.tool != "add_task" or date.fromisoformat(self.due).isoformat() != self.due)):
            raise ValueError("Invalid date or duration")
        if bool(self.text) == (self.tool == "list_tasks"):
            raise ValueError("Unexpected or missing text")
        if self.tool not in ("create_note","save_note") and len(self.text) > 500:
            raise ValueError("Keep this action under 500 characters")
        if self.tool == "calculate" and not EXPRESSION.fullmatch(self.text):
            raise ValueError("Use two decimal numbers with +, -, * or /")
        return self


class Plan(Strict):
    steps: list[Call] = Field(min_length=1, max_length=12)


class Task(Strict):
    id: str = Field(pattern=r"^[a-f0-9-]{36}$")
    text: str = Field(min_length=1, max_length=500)
    due: str = ""
    done: bool = False
    priority: Literal["normal","high","low"] = "normal"
    remind_time: str = Field(default="",pattern=r"^(?:([01]\d|2[0-3]):[0-5]\d)?$")

    @model_validator(mode="after")
    def validate_task(self) -> Self:
        Call(tool="add_task", text=self.text, due=self.due)
        if self.due:
            local(self.due+"T"+(self.remind_time or "09:00"))
        return self


def tasks(db):
    return [Task(**row) for row in db.execute("""select id,text,due,done,priority,remind_time from tasks order by done,
        case priority when 'high' then 0 when 'low' then 2 else 1 end, due='', due, rowid desc""")]


def put_task(db, task: Task, *, importing=False):
    conflict = "nothing" if importing else """update set text=excluded.text,due=excluded.due,
        done=excluded.done,priority=excluded.priority,remind_time=excluded.remind_time,
        alarm=case when due=excluded.due and remind_time=excluded.remind_time
        then alarm else excluded.alarm end"""
    alarm=task_alarm(task.due,task.remind_time)
    db.execute("""insert into tasks(id,text,due,done,priority,remind_time,alarm)
        values(:id,:text,:due,:done,:priority,:remind_time,:alarm) on conflict(id) do """+conflict,
        {**task.model_dump(),"alarm":alarm})


def execute(call: Call, db, memory) -> str:
    if call.tool == "schedule":
        end = local(call.due)+timedelta(minutes=call.minutes or 30)
        try:
            item = Appointment(title=call.text, start=call.due,
                               end=end.replace(tzinfo=None).isoformat(timespec="minutes"), reminder=0 if call.at_start else 10)
        except ValueError:
            raise ModelError("invalid_agent_plan") from None
        schedule(db, item)
        return "Scheduled in Calendar with a reminder at start." if call.at_start else "Scheduled in Calendar with a 10-minute reminder."
    if call.tool == "add_task":
        put_task(db, Task(id=str(uuid4()), text=call.text, due=call.due))
        return "Added to Tasks."
    if call.tool == "complete_task":
        rows=db.execute("select id from tasks where done=0 and text=? collate nocase limit 2",(call.text,)).fetchall()
        if len(rows)!=1:
            raise ModelError("task_ambiguous")
        db.execute("update tasks set done=1 where id=?",(rows[0][0],))
        return "Completed in Tasks."
    if call.tool == "save_note":
        db.execute("insert into knowledge(id,title,body,tags,updated) values(?,?,?,?,?)",
                   (str(uuid4()),call.text.splitlines()[0][:160],call.text,"WOOD",datetime.now(timezone.utc).isoformat()))
        return "Saved in Knowledge."
    if call.tool == "list_tasks":
        pending = [t for t in tasks(db) if not t.done]
        lines = [f"• {t.text}" + (f" · {t.due}" if t.due else "") for t in pending[:20]]
        return "\n".join([f"{len(pending)} open tasks", *lines])
    if call.tool == "remember":
        saved = memory.save(call.text, transaction=db)
        return "Saved in Memory." if saved else "Already in Memory."
    if call.tool == "calculate":
        a, symbol, b = EXPRESSION.fullmatch(call.text).groups()
        if symbol == "/" and not Decimal(b):
            raise ModelError("division_by_zero")
        return format(OPS[symbol](Decimal(a), Decimal(b)), "f")
    if call.tool == "create_note":
        # The note lives in the run. Downloading it is an explicit browser action.
        return "Note saved in this run."
    raise ModelError("invalid_agent_plan")
