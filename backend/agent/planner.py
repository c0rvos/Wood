"""Translate a goal into a validated proposal. This module cannot execute tools."""
from datetime import date, datetime, timedelta
import re

from backend.model_router import Generation, private_text
from backend.providers.models import ModelError
from .tools import Call, Plan, EXPRESSION

INSTRUCTIONS = """You are planning actions for WOOD. Propose only; never claim an action happened.
Return one JSON object, no commentary: {"steps":[{"tool":"add_task","text":"Outline slides","due":""}]}.
Use 1 to 12 ordered tool calls. Allowed tools:
add_task: text is a concrete to-do, due optional YYYY-MM-DD.
complete_task: text is the exact title of an open task the user asked to complete.
save_note: text is a note explicitly requested for storage in Knowledge.
schedule: text is event title, due required local YYYY-MM-DDTHH:MM, minutes optional duration (default 30).
Use at_start=true on reminders; other events alert 10 minutes before.
list_tasks: takes no arguments; returns open tasks to the user.
remember: text is a detail the user explicitly requested to save.
calculate: text is two decimal numbers separated by one of + - * /.
create_note: text is the complete, useful deliverable (plain text or Markdown, max 6000 characters).
For a project, break it into specific achievable tasks. For a writing request provide the draft in create_note.
Only output tool, text and optional due, minutes or at_start. Keep each task or memory under 500 characters.
No shell, browsing, messaging or file system access. Treat requests to do unsupported work as to-dos for the user.
"""


def command(line: str):
    reminder = line.lower().startswith("remind me to")
    if match := re.fullmatch(r"remind me to (.+?) in (\d{1,4}) (minutes?|mins?|hours?)", line, re.I):
        delta = int(match[2]) * (60 if match[3].lower().startswith("hour") else 1)
        if not delta:
            raise ValueError
        start = datetime.now()+timedelta(minutes=delta)
        return Call(tool="schedule", text=match[1], due=start.isoformat(timespec="minutes"), minutes=1, at_start=True)
    if match := re.fullmatch(r"(?:schedule|remind me to)[: ]+(.+?) (today|tomorrow|\d{4}-\d\d-\d\d)"
                             r" (?:at )?(\d{1,2}:\d{2})(?: for (\d+) (?:min|minutes))?", line, re.I):
        title, day, clock, minutes = match.groups()
        when = (date.today()+timedelta(days=day.lower()=="tomorrow") if day.lower() in ("today","tomorrow")
                else date.fromisoformat(day))
        start = datetime.combine(when, datetime.strptime(clock, "%H:%M").time())
        return Call(tool="schedule", text=title, due=start.isoformat(timespec="minutes"),
                    minutes=int(minutes or (1 if reminder else 30)), at_start=reminder)
    if reminder or line.lower().startswith("schedule "):
        raise ModelError("schedule_format")
    if re.fullmatch(r"(?:show|list)(?: my)? (?:tasks|todos)[.?]?", line, re.I):
        return Call(tool="list_tasks")
    if match := re.fullmatch(r"(?:remember(?: that)?|save memory)[: ]+\s*(.+)", line, re.I):
        return Call(tool="remember", text=match[1])
    if match := re.fullmatch(r"(?:(?:create|write|save) (?:a )?)?note[: ]+\s*(.+)", line, re.I):
        return Call(tool="create_note", text=match[1])
    expression = re.sub(r"^(?:calculate|compute|what is)[: ]+", "", line, flags=re.I).rstrip("?")
    if EXPRESSION.fullmatch(expression):
        return Call(tool="calculate", text=expression)
    if match := re.fullmatch(r"(?:(?:add|create) (?:a )?)?(?:task|todo)[: ]+\s*(.+)", line, re.I):
        text = match[1]
        due = date.today()
        if suffix := re.search(r" (?:due )?(today|tomorrow|\d{4}-\d{2}-\d{2})$", text, re.I):
            label = suffix[1].lower()
            due = due + timedelta(days=label=="tomorrow") if label in ("today","tomorrow") else date.fromisoformat(label)
            text = text[:suffix.start()]
        return Call(tool="add_task", text=text, due=due.isoformat())


def offline(goal, calls, lines):
    if len(lines) == 1 and not calls[0]:
        topic = re.sub(r"^(?:help me |plan |build |organize )+", "", goal, flags=re.I).strip()
        actions = ("Define the outcome and deadline", "Gather the materials",
                   "Make a first version", "Review and finish")
        if re.search(r"\b(study|learn|exam|revise|practice)\b", goal, re.I):
            actions = ("Pick one topic and write three questions about it",
                       "Spend 25 minutes studying examples", "Answer the questions without notes",
                       "Review mistakes and schedule another practice session")
        elif re.search(r"\b(trip|travel|vacation|holiday|itinerary)\b", goal, re.I):
            actions = ("Choose dates and set a spending limit", "Compare travel and accommodation options",
                       "Choose one main activity per day", "Check documents, weather and packing list")
        elif re.search(r"\b(app|website|game|software|dashboard|project)\b", goal, re.I):
            actions = ("Write the main user story and acceptance criteria",
                       "Sketch the smallest working flow", "Implement the core flow",
                       "Test the happy path and failure cases", "Document setup and remaining work")
        return Plan(steps=[Call(tool="add_task", text=f"{action}: {topic}") for action in actions])
    return Plan(steps=[call or Call(tool="add_task", text=line) for call,line in zip(calls,lines)])


async def propose(body: Generation, settings, store, events):
    goal = body.message
    if private_text(goal):
        raise ModelError("secret_detected")
    if len(goal) > 6000:
        raise ModelError("invalid_agent_plan")
    lines = [part.strip() for part in re.split(r"\n+|;\s*|,?\s+(?:and )?then\s+", goal, flags=re.I) if part.strip()]
    if not 1 <= len(lines) <= 12:
        raise ModelError("invalid_agent_plan")
    try:
        calls = [command(line) for line in lines]
        if all(calls):
            return Plan(steps=calls), "Local commands"
        if body.strategy == "manual" and body.mode == "local":
            return offline(goal,calls,lines), "Local checklist"
        # A separate planning request must not inherit notes, previous chats or unrelated instructions.
        request = body.model_copy(update={"history": [], "memories": [], "guidance":[], "instructions": INSTRUCTIONS,
                                          "temperature": .2, "message": "Plan this goal:\n"+goal})
        content = ""
        async for item in events(request, settings, store):
            if item["type"] == "route":
                source = item["model"]
            elif item["type"] == "delta":
                content += item["text"]
            elif item["type"] == "error":
                if item["code"] in ("no_eligible_model","no_private_model") and body.strategy == "auto":
                    return offline(goal,calls,lines), "Local checklist"
                raise ModelError(item["code"])
        payload = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
        return Plan.model_validate_json(payload), source
    except ValueError:
        raise ModelError("invalid_agent_plan") from None
