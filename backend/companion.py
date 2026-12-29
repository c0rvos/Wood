"""WOOD's local, editable facts. Only direct user statements are considered for learning."""
from contextlib import closing, contextmanager, nullcontext
import random
import re
import sqlite3
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.model_router import private_text
from backend.providers.models import ModelError


def fact(text):
    """Return a stable subject for corrections, without inferring anything from a question."""
    sentence = text.strip().rstrip(".!")
    if len(sentence) > 140 or re.search(r"[\n:;?@/]|(?:\d[ -]?){5}|\b(?:don['’]t|do not|never) (?:save|remember|store)\b", sentence, re.I):
        return None
    if match := re.fullmatch(r"(?:i prefer|please (?:give me|use|write)) (short|concise|brief|detailed|long|step.by.step) (?:answers|replies|responses|explanations)",sentence,re.I):
        return "reply style",match[1]
    if match := re.fullmatch(r"(?:i work as|i['’]m|i am) (?:a|an) ([\w -]{0,60}(?:engineer|developer|designer|student|teacher|artist|programmer|writer))",sentence,re.I):
        return "role",match[1]
    if match := re.fullmatch(r"(?:i['’]m|i am) (?:currently )?(working on|building|learning) ([\w '’+#-]{1,80})",sentence,re.I):
        return ("learning" if match[1].lower()=="learning" else "project"), match[2]
    match = re.fullmatch(r"(?:my name is|call me) ([^\W\d_][^\W\d_ '’-]*(?: [^\W\d_]+){0,3})", sentence, re.I)
    if match and match[1].casefold() not in {"later", "tomorrow", "back", "now", "tonight"}:
        return "name", match[1]
    match = re.fullmatch(r"my favou?rite ([\w -]{1,32}) is ([\w '’+-]{1,75})", sentence, re.I)
    if match:
        return "favorite "+match[1].casefold().replace("colour", "color"), match[2]
    match = re.fullmatch(r"(?:i (?:love|like|prefer|enjoy)|my hobby is) ([\w '’+-]{1,75})", sentence, re.I)
    if match:
        return "interest:"+match[1].casefold(), match[1]
    match = re.fullmatch(r"my (goal|project|dog|cat) is (?:called |named )?([\w '’+-]{1,85})", sentence, re.I)
    if match:
        return match[1].casefold(), match[2]


def relevant(question, items):
    from collections import Counter
    from math import log
    aliases = {"favourite":"favorite","colour":"color","hobbies":"hobby","projects":"project",
               "cats":"cat","dogs":"dog","goals":"goal","interests":"interest"}
    def terms(text):
        return {aliases.get(w,w) for w in re.findall(r"\w{3,}", text.casefold())} - {
            "the","and","what","your","you","for","are","that","can","like","about","with","tell","remember"}
    words = terms(question)
    documents = [terms(i["text"]) for i in items]
    counts = Counter(word for doc in documents for word in doc & words)
    ranked = []
    for item,doc in zip(items,documents):
        subject = item["subject"] or ""
        affinity = subject.startswith("interest:") and words & {"recommend","suggest","hobby","bored","interest"}
        score = sum(1+log((len(items)+1)/counts[w]) for w in doc & words)
        if words and words<=doc:
            score += 3
        if subject in ("name","reply style") or affinity:
            score += 1
        if score:
            ranked.append((item.get("pinned",0),score,item["text"]))
    ranked.sort(key=lambda row:row[:2],reverse=True)
    return [text for _,_,text in ranked[:12]]


class Companion:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                create table if not exists facts(
                  id text primary key, text text not null, subject text unique, learned integer not null);
                create table if not exists options(id integer primary key, learning integer not null);
                insert or ignore into options values(1,1);
            """)
            if "pinned" not in {row["name"] for row in db.execute("pragma table_info(facts)")}:
                db.execute("alter table facts add column pinned integer not null default 0")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            with db:
                yield db

    def state(self):
        with self.connect() as db:
            return {"learning": bool(db.execute("select learning from options").fetchone()[0]),
                    "items": [dict(r) for r in db.execute("select * from facts order by pinned desc,rowid desc")]}

    def save(self, text, *, learned=False, editing=None, transaction=None):
        text = text.strip()
        if not text or len(text) > 500:
            raise ModelError("memory_length")
        if private_text(text):
            raise ModelError("secret_detected")
        parsed = fact(text)
        subject = parsed[0] if parsed else None
        with (self.connect() if transaction is None else nullcontext(transaction)) as db:
            if transaction is None:
                db.execute("begin immediate")
            if learned and (not parsed or not db.execute("select learning from options").fetchone()[0]):
                return False
            if learned and db.execute("select 1 from facts where subject=? and pinned=1", (subject,)).fetchone():
                return False
            if editing:
                if db.execute("select 1 from facts where subject=? and id<>?", (subject, editing)).fetchone():
                    raise ModelError("memory_conflict")
                if not db.execute("update facts set text=?,subject=?,learned=0 where id=?",
                                  (text, subject, editing)).rowcount:
                    raise ModelError("memory_conflict")
                return True
            if db.execute("select 1 from facts where text=? collate nocase", (text,)).fetchone():
                return False
            db.execute("""insert into facts(id,text,subject,learned) values(?,?,?,?)
                          on conflict(subject) do update set text=excluded.text,learned=excluded.learned""",
                       (str(uuid4()), text, subject, learned))
            return True

    def learning_enabled(self):
        with self.connect() as db:
            return bool(db.execute("select learning from options").fetchone()[0])

    def respond(self, message, *, record=True):
        text = message.strip()
        if private_text(text):
            raise ModelError("secret_detected")
        explicit = re.fullmatch(r"remember(?: that)?(?:\s*:\s*|\s+)(.+)", text, re.I | re.S)
        if text.endswith("?") and not re.match(r"remember\s*:", text, re.I):
            explicit = None
        learned = False
        reply = None
        if record and explicit:
            self.save(explicit[1])
            reply = "Tucked away in my memory on this PC. You can change it anytime in Memory."
        elif record:
            from backend.wood import safe
            if safe(text) and not re.search(r"[`<>]|\b(?:pretend|hypothetically|imagine|roleplay|example)\b",text,re.I):
                for part in re.split(r"(?<=[.!?])\s+|,\s+(?=(?:and )?(?:i |my |i['’]m ))",text)[:8]:
                    part = re.sub(r"^(?:(?:actually|correction|and)[, :]+)+","",part.strip(),flags=re.I)
                    if fact(part):
                        learned = self.save(part,learned=True) or learned
        state = self.state()
        items = state["items"]
        values = {i["subject"]: parsed[1] for i in items if i["subject"] and (parsed := fact(i["text"]))}
        name = values.get("name")
        likes = [v for k,v in values.items() if k.startswith("interest:")]
        greeting = f", {name}" if name else ""
        q = text.casefold().rstrip("!.? ").replace("’", "'").replace("favourite", "favorite").replace("colour","color")
        if re.fullmatch(r"(?:(?:show|list) )?(?:my )?memor(?:y|ies)|what do you (?:know|remember) about me", q):
            reply = "\n".join("• "+i["text"] for i in items[:20]) or "My notebook is empty. Try “Remember: I love jasmine tea.”"
            if len(items) > 20:
                reply += "\nOpen Memory to see the rest."
        elif q in ("what do i like", "what do i love", "what are my hobbies"):
            reply = "You’ve mentioned "+", ".join(likes[:10])+"." if likes else "I don’t know yet. What do you like?"
        elif match := re.fullmatch(r"(?:what(?:'s| is)|do you (?:know|remember)) my (name|favorite [\w -]+|goal|project|cat|dog|role|reply style)", q):
            topic = match[1]
            reply = (f"Your {topic} is {values[topic]}." if topic in values
                      else f"I don’t know your {topic} yet. Want to tell me?")
        elif q in ("what am i learning","what am i working on","what am i building"):
            topic = "learning" if q.endswith("learning") else "project"
            reply = ("You’re learning " if topic=="learning" else "You’re working on ")+values[topic]+"." if topic in values else "I don’t know yet."

        # Short offline exchanges are also available when Auto has no eligible model.
        fallback = None
        if re.fullmatch(r"(?:hi|hey|hello|good (?:morning|evening|night))(?: wood)?", q):
            fallback = random.choice([f"Hey{greeting}! What’s the best part of your day so far?",
                                      f"Hi{greeting}! Shall we tackle something together, or just chat?"])
        elif q in ("who are you", "what's your name", "what is your name"):
            fallback = "I’m WOOD, your personal AI assistant. I can help with tasks or keep you company."
        elif q in ("how are you", "how are you wood", "how's it going"):
            fallback = f"I’m here and ready to help. How are you doing{greeting}?"
        elif q in ("tell me a joke", "make me laugh"):
            fallback = random.choice(["Why did the tree take a nap? It was feeling a little rooted to the spot.",
                                      "I tried to organize my leaves alphabetically. Now it’s a filing forest."])
        elif q in ("i'm sad", "i am sad", "i feel sad", "i had a bad day", "i feel lonely", "i'm lonely"):
            fallback = f"That sounds hard{greeting}. Do you want to talk about it, or would a little distraction help?"
        elif q in ("i'm bored", "i am bored", "what should i do", "give me a challenge"):
            fallback = (f"You mentioned {random.choice(likes)}. Tiny challenge: in five minutes, sketch a "
                        "postcard about it using just three colors. What would you put on the front?"
                        if likes else "Find three things on your desk that could belong to a tiny explorer. Which one is their boat?")
        elif q in ("i had a good day", "i did it", "i finished", "i made it"):
            fallback = f"High five{greeting}! What’s the part you’re proudest of?"
        elif q in ("what should i work on", "help me focus", "i'm overwhelmed"):
            goal = values.get("goal") or values.get("project")
            fallback = (f"Let’s start small with “{goal}”." if goal else "Pick one task that would make tomorrow a little easier.")
            fallback += " What’s the first step you can take in two minutes? Type “Start focus” when you’re ready."
        elif parsed := fact(text):
            if parsed[0] == "name":
                fallback = f"Nice to meet you, {parsed[1]}!"
            elif parsed[0] == "favorite color":
                fallback = f"{parsed[1].capitalize()}! I’m picturing a little scarf in that shade."
            elif parsed[0] == "reply style":
                fallback = f"Got it — I’ll aim for {parsed[1]} answers."
            elif parsed[0] == "role":
                fallback = f"Good to know you work as a {parsed[1]}. I’ll keep that in mind."
            elif parsed[0] == "project":
                fallback = f"I’ll remember you’re working on {parsed[1]}."
            elif parsed[0] == "learning":
                fallback = f"Nice — you’re learning {parsed[1]}. I’ll remember that."
            else:
                fallback = f"{parsed[1]}! What got you interested in that?"
        return {"reply": reply, "fallback": fallback, "learned": learned,
                "context": relevant(text, items)}


class Note(BaseModel):
    text: str = Field(max_length=500)
    id: str | None = None


class Learning(BaseModel):
    learning: bool


class Pin(BaseModel):
    pinned: bool


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


def companion_routes(memory: Companion):
    router = APIRouter(prefix="/api/v1")

    @router.get("/memories")
    def memories():
        return memory.state()

    @router.post("/memories")
    def save(body: Note):
        memory.save(body.text, editing=body.id)
        return memory.state()

    @router.patch("/memories")
    def learning(body: Learning):
        with memory.connect() as db:
            db.execute("update options set learning=?", (body.learning,))
        return memory.state()

    @router.delete("/memories/{mid}")
    def forget(mid: str):
        with memory.connect() as db:
            db.execute("delete from facts where id=?", (mid,))
        return memory.state()

    @router.patch("/memories/{mid}")
    def pin(mid: str, body: Pin):
        with memory.connect() as db:
            db.execute("update facts set pinned=? where id=?", (body.pinned, mid))
        return memory.state()

    @router.post("/companion")
    def companion(body: Message):
        return memory.respond(body.message)

    return router
