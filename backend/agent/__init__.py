"""Local agent runs, task tracking and revision-bound approval decisions."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import Field

from backend.model_router import Generation
from backend.personal import task_alarm
from backend.providers.models import ModelError
from .planner import propose
from .tools import Call, Plan, Strict, Task, execute, put_task, tasks


def timestamp():
    return datetime.now(timezone.utc).isoformat()


class Proposal(Strict):
    mode: Literal["plan", "build"]
    request: Generation


class Step(Strict):
    call: Call
    state: Literal["pending", "done", "rejected", "failed", "cancelled"] = "pending"
    result: str = ""
    approved_at: str | None = None


class Run(Strict):
    id: str = Field(default_factory=lambda: str(uuid4()))
    goal: str
    source: str
    state: Literal["draft", "review", "completed", "partial", "cancelled"]
    revision: int = 1
    steps: list[Step]
    updated_at: str = Field(default_factory=timestamp)


class Decision(Strict):
    revision: int = Field(ge=1, strict=True)
    action: Literal["edit", "build", "approve", "approve_all", "reject", "cancel"]
    plan: Plan | None = None


class TaskBatch(Strict):
    items: list[Task] = Field(min_length=1, max_length=1000)
    importing: bool = False


def load(db, rid):
    row = db.execute("select payload from agent_runs where id=?", (str(rid),)).fetchone()
    if not row:
        raise ModelError("run_missing", 404)
    return Run.model_validate_json(row[0])


def persist(db, run):
    run.updated_at = timestamp()
    db.execute("insert or replace into agent_runs values(?,?,?)",
               (run.id, run.updated_at, run.model_dump_json()))
    return run


def decide(run, decision, db, memory):
    if decision.revision != run.revision or run.state not in ("draft","review"):
        raise ModelError("run_changed", 409)
    action = decision.action
    if (action == "edit") != (decision.plan is not None):
        raise ModelError("invalid_agent_plan")
    pending = [step for step in run.steps if step.state == "pending"]
    if action == "cancel":
        for step in pending:
            step.state = "cancelled"
        run.state = "cancelled"
    elif action == "edit":
        if len(pending) != len(run.steps):
            raise ModelError("run_changed", 409)
        run.steps = [Step(call=call) for call in decision.plan.steps]
    elif action == "build" and run.state == "draft":
        run.state = "review"
    elif run.state == "review" and action in ("approve", "approve_all", "reject"):
        # Execute only the stored calls. Approval cannot carry replacement arguments.
        for step in pending if action == "approve_all" else pending[:1]:
            if action == "reject":
                step.state = "rejected"
                break
            step.approved_at = timestamp()
            db.execute("savepoint tool_call")
            try:
                step.result = execute(step.call, db, memory)
                step.state = "done"
            except ModelError as exc:
                db.execute("rollback to tool_call")
                step.state = "failed"
                step.result = {"division_by_zero":"Cannot divide by zero.",
                               "task_ambiguous":"No unique open task with that title. Check Tasks.",
                               "schedule_conflict":"That time is busy. Choose another slot in Calendar."}.get(exc.code, "Action failed.")
                break
            finally:
                db.execute("release tool_call")
        if not any(s.state == "pending" for s in run.steps):
            run.state = "completed" if all(s.state == "done" for s in run.steps) else "partial"
    else:
        raise ModelError("approval_required", 409)
    run.revision += 1
    return persist(db, run)


def agent_routes(settings, memory, repository, events):
    router = APIRouter()
    with memory.connect() as db:
        db.executescript("""
            create table if not exists tasks(
                id text primary key, text text not null, due text not null, done integer not null);
            create table if not exists agent_runs(
                id text primary key, updated_at text not null, payload text not null);
        """)
        if "priority" not in {row["name"] for row in db.execute("pragma table_info(tasks)")}:
            db.execute("alter table tasks add column priority text not null default 'normal'")
        columns={row["name"] for row in db.execute("pragma table_info(tasks)")}
        if "remind_time" not in columns:
            db.execute("alter table tasks add column remind_time text not null default ''")
        if "alarm" not in columns:
            db.execute("alter table tasks add column alarm integer")
            # Don't send a backlog of alerts for old or undated tasks on upgrade.
            for row in db.execute("select id,due from tasks where done=0 and due between date('now','localtime') and '2200-12-31'"):
                db.execute("update tasks set alarm=? where id=?", (task_alarm(row["due"],""),row["id"]))
        db.execute("create index if not exists task_alarm on tasks(alarm)")

    @router.get("/tasks")
    def list_tasks() -> list[Task]:
        with memory.connect() as db:
            return tasks(db)

    @router.post("/tasks")
    def save_tasks(body: TaskBatch) -> list[Task]:
        with memory.connect() as db:
            for item in body.items:
                put_task(db, item, importing=body.importing)
            return tasks(db)

    @router.delete("/tasks/{tid}")
    def remove_task(tid: UUID) -> list[Task]:
        with memory.connect() as db:
            db.execute("update calendar set task_id=null,alarm=null,reminder=null where task_id=?", (str(tid),))
            db.execute("delete from tasks where id=?", (str(tid),))
            return tasks(db)

    @router.get("/agent/runs")
    def history(offset: int = Query(0, ge=0)):
        with memory.connect() as db:
            rows = db.execute("select payload from agent_runs order by updated_at desc limit 30 offset ?", (offset,))
            result = []
            for row in rows:
                run = Run.model_validate_json(row[0])
                result.append({"id":run.id, "goal":run.goal[:120], "state":run.state,
                               "done":sum(step.state=="done" for step in run.steps),
                               "total":len(run.steps), "updated_at":run.updated_at})
            return result

    @router.post("/agent/runs")
    async def create_run(body: Proposal, request: Request, store=Depends(repository)) -> Run:
        plan, source = await propose(body.request, settings, store, events)
        if await request.is_disconnected():
            raise ModelError("invalid_request")
        run = Run(goal=body.request.message, source=source,
                  state="draft" if body.mode=="plan" else "review",
                  steps=[Step(call=call) for call in plan.steps])
        with memory.connect() as db:
            return persist(db, run)

    @router.get("/agent/runs/{rid}")
    def get_run(rid: UUID) -> Run:
        with memory.connect() as db:
            return load(db, rid)

    @router.post("/agent/runs/{rid}")
    def review(rid: UUID, body: Decision) -> Run:
        with memory.connect() as db:
            # A single transaction serializes concurrent approvals and commits tool effects with their receipt.
            db.execute("begin immediate")
            return decide(load(db, rid), body, db, memory)

    @router.delete("/agent/runs/{rid}")
    def delete_run(rid: UUID, revision: int = Query(ge=1)):
        with memory.connect() as db:
            db.execute("begin immediate")
            if load(db, rid).revision != revision:
                raise ModelError("run_changed", 409)
            db.execute("delete from agent_runs where id=?", (str(rid),))
            return {"deleted":True}

    return router
