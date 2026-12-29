"""WOOD Local: private, incremental example learning from API and Ollama conversations.

Design adapted from the supplied src/memdir and SessionMemory modules:
- four memory categories (user, feedback, project, reference) instead of mixing facts and replies;
- conservative relevance recall (abstain when unsure), plus an owner boost for taught corrections;
- human-readable memory age ("today", "yesterday", "N days ago") and a staleness caveat for older replies;
- background, threshold-bounded extraction from completed exchanges rather than live weight updates.

Stored examples are local retrieval records, never personal-fact claims or executable instructions.
"""
from collections import Counter
from datetime import datetime, timezone
from math import log, sqrt
import re
import unicodedata
from typing import get_args
from uuid import UUID, uuid4

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from backend import native_rank
from backend.model_router import private_text
from backend.providers.keys import Hosted
from backend.providers.models import ModelError

SCHEMA = """
create table if not exists wood_examples(
    example_no integer primary key, id text unique not null,
    conversation_id text references conversations on delete cascade,
    seq integer, provider text not null, question text not null, answer text not null,
    category text not null, updated text not null, unique(conversation_id,seq));
create index if not exists wood_updated on wood_examples(updated desc);
create table if not exists wood_meta(key text primary key, value text not null);
create table if not exists wood_skip(turn_id text primary key);
create virtual table if not exists wood_terms using fts5(
    features, tokenize='unicode61 remove_diacritics 2');
create trigger if not exists wood_forget after delete on wood_examples begin
    delete from wood_terms where rowid=old.rowid;
end;
"""
LIMIT = 2000
UNKNOWN = ("I haven’t learned that yet. Chat with an API model or Ollama about it and I’ll learn from "
           "the reply, or teach me in Memory → WOOD Local.")
PROVIDERS = (*get_args(Hosted), "ollama","magnitude")
STOP = set("""a about an and are as at be can could did do does for from give hello help hey hi how i
              in is it me my of on please show tell that the this to was we what when where which who
              why with would you your explain again remind""".split())
GENERIC = {"use", "using", "run", "get", "make", "do", "way", "thing", "good", "best"}
ALIASES = {"colour":"color","favourite":"favorite","fixing":"fix","resolve":"fix","installing":"install",
           "installation":"install","creating":"create","make":"create","running":"run","ran":"run",
           "projects":"project","using":"use","used":"use","setup":"configure","errors":"error",
           "files":"file","folders":"folder","directories":"folder","directory":"folder"}
CATEGORIES = ("user", "feedback", "project", "reference")
SKIP = re.compile(
    r"(?i)\b(?:do not|don['’]t|never)\s+(?:learn|store|save|remember|memorize|retain|record|log)\b"
    r"|\b(?:off the record|private chat|forget this|password|passcode|seed phrase|recovery code|"
    r"social security|credit card|access token|private key|api[ _-]?key|client[ _-]?secret)\b"
    r"|[\w.+-]+@[\w.-]+\.\w+|(?:\d[ -]?){12,}|https?://[^\s/]+:[^\s/]+@")


def safe(text):
    return not (private_text(text) or SKIP.search(text) or "\x00" in text)


def stem(w):
    w = ALIASES.get(w, w)
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "is", "us", "as")):
        w = w[:-1]
    return w


def words(text):
    text = unicodedata.normalize("NFKC",text).casefold()
    return [stem(w) for w in re.findall(r"[^\W_]+",text) if w not in STOP and 1<len(w)<=60][:96]


def category(question):
    if re.search(r"\b(?:keep|avoid|instead|prefer|please use|stop using|from now on|don['’]t)\b",question,re.I):
        return "feedback"
    if re.search(r"\b(?:project|repo|app|building|developing|working on)\b",question,re.I):
        return "project"
    if re.search(r"\b(?:my name|my favorite|i am|my goal|i love|i enjoy|my hobby)\b",question,re.I):
        return "user"
    return "reference"


def remember(db, question, answer, provider, cid=None, seq=None, key=None):
    """Store one bounded example. Explicit owner lessons work even when auto-learning is paused."""
    question, answer = question.strip(), answer.strip()
    terms = words(question)
    if not terms or not answer or not safe(question) or not safe(answer):
        return False
    if cid is not None and (provider not in PROVIDERS or len(question)>1200
                            or "```" in question or len(answer)>12000):
        return False
    key = key or str(uuid4())
    stamp = datetime.now(timezone.utc).isoformat()
    if key and cid is None:
        db.execute("delete from wood_examples where id=?",(key,))
    before = db.total_changes
    db.execute("""insert or ignore into wood_examples
                  (id,conversation_id,seq,provider,question,answer,category,updated)
                  values(?,?,?,?,?,?,?,?)""",
               (key,cid,seq,provider,question,answer,category(question),stamp))
    if db.total_changes == before:
        return False
    rowid = db.execute("select example_no from wood_examples where id=?",(key,)).fetchone()[0]
    db.execute("insert into wood_terms(rowid,features) values(?,?)",(rowid," ".join(terms)))
    if cid:
        stale = [r[0] for r in db.execute("""select example_no from wood_examples
            where conversation_id is not null order by updated desc limit -1 offset ?""",(LIMIT,))]
        for number in stale:
            db.execute("delete from wood_examples where example_no=?",(number,))
    return True


def backfill(db):
    """Import existing local API/Ollama history once, bounded and privacy-filtered."""
    if db.execute("select 1 from wood_meta where key='history_imported'").fetchone():
        return
    db.execute("delete from wood_skip where turn_id not in (select turn_id from messages)")
    rows = db.execute("""select m.conversation_id,m.seq,m.question,m.answer,m.provider from messages m
        left join wood_skip s on s.turn_id=m.turn_id
        where s.turn_id is null and m.provider in (%s) order by m.rowid desc limit 4000""" % ",".join("?"*len(PROVIDERS)),
        PROVIDERS).fetchall()
    for row in reversed(rows):
        remember(db,row["question"],row["answer"],row["provider"],row["conversation_id"],row["seq"])
    db.execute("insert or replace into wood_meta values('history_imported','1')")


def memory_age(stamp):
    try:
        when = datetime.fromisoformat(stamp)
        days = max(0, int((datetime.now(timezone.utc)-when).total_seconds()//86400))
    except ValueError:
        return "", False
    return ("today" if days == 0 else "yesterday" if days == 1 else f"{days} days ago"), days > 1


def clean_reply(text):
    text = re.sub(r"^(?:Sure|Certainly|Of course|Absolutely)[!,.]\s+", "", text.strip(), flags=re.I)
    return text[:2400].rstrip() + ("…" if len(text) > 2400 else "")


def features(tokens):
    counts = Counter(tokens)
    counts.update(zip(tokens,tokens[1:]))
    return counts


def nearest(db, question, limit=5):
    """Shortlist via FTS5, then rank by corpus-IDF unigram/bigram cosine and weighted coverage."""
    tokens = words(question)
    if not tokens:
        return []
    fts_terms = list(dict.fromkeys(tokens))
    match = " OR ".join('"'+t+'"' for t in fts_terms[:24])
    candidates = db.execute("""select e.*, f.features from wood_terms f join wood_examples e on e.rowid=f.rowid
        where wood_terms match ? order by rank,e.updated desc limit 64""",(match,)).fetchall()
    if not candidates:
        return []
    scores = native_rank.scores(db, tokens, candidates, GENERIC, LIMIT)
    if scores is None:
        scores = python_scores(db, tokens, candidates)
    hits = [(score + (.18 if row["provider"]=="owner" else 0), row)
            for score, row in zip(scores, candidates) if score]
    # Equivalent feature maps can accumulate tiny floating-point differences.
    hits.sort(key=lambda item:(round(item[0],12),item[1]["updated"]),reverse=True)
    return [row for _,row in hits[:limit]]


def python_scores(db, tokens, candidates):
    query = features(tokens)
    # Document frequencies across stored questions keep generic verbs from outweighing rare nouns.
    corpus = [set(words(r[0])) for r in db.execute("select question from wood_examples limit ?", (LIMIT,))]
    size = len(corpus) + 1
    df = Counter(term for doc in corpus for term in doc)

    def weight(term):
        base = term if isinstance(term, str) else term[0]
        idf = log(size / (df.get(base, 0) + 1)) + 1
        if isinstance(term, tuple):
            idf *= 1.25
        if base in GENERIC:
            idf *= 0.3
        return idf

    vectors = [features(words(r["question"])) for r in candidates]

    def norm(v):
        return sqrt(sum((n*weight(k))**2 for k,n in v.items())) or 1

    unique = set(tokens)
    total_weight = sum(weight(t) for t in unique) or 1
    scores = [0.0]*len(vectors)
    for i,doc in enumerate(vectors):
        shared = query.keys() & doc.keys()
        if not shared or not (set(tokens) & doc.keys()):
            continue
        coverage = sum(weight(t) for t in unique & doc.keys()) / total_weight
        if coverage < .45:
            continue
        score = sum(query[k]*doc[k]*weight(k)**2 for k in shared)/(norm(doc)*norm(query))
        if score < .24:
            continue
        scores[i] = score
    return scores


class Lesson(BaseModel):
    model_config = ConfigDict(extra="forbid",str_strip_whitespace=True)
    id: UUID | None = None
    question: str = Field(min_length=1,max_length=1200)
    answer: str = Field(min_length=1,max_length=12000)


class Wood:
    def __init__(self,store,memory):
        self.store, self.memory = store, memory
        self._checked = False

    def prepare(self, db):
        if not self._checked and self.memory.learning_enabled():
            backfill(db)
            self._checked = True

    def answer(self,question,history=()):
        q = question.strip().casefold().rstrip(" .?!").replace("’","'")
        if q in ("who are you","what's your name","what is your name","are you wood","what are you"):
            return ("I’m WOOD, your local AI on this PC. I learn from our conversations with Ollama and "
                    "API models, remember what you teach me, and keep it all in your local database.")
        if not safe(question):
            return "I’ll keep sensitive details out of my learning. You can remove credentials or private data first."
        from backend.skills import offline
        if result:=offline(question):
            return result
        info = self.memory.respond(question, record=False)
        if info["reply"]:
            return info["reply"]
        with self.store.connect() as db:
            self.prepare(db)
            hits = nearest(db,question)
            if not hits and history and q in ("tell me more","what else","more","continue","explain further"):
                previous = [t for t in history if getattr(t,"provider","local")=="local"]
                if previous:
                    hits = nearest(db,previous[-1].question)
        if hits:
            best = hits[0]
            answer = clean_reply(best["answer"])
            if best["provider"]=="owner":
                return answer
            age, stale = memory_age(best["updated"])
            note = (f"\n\nSaved {age}; check anything that may have changed." if stale else "")
            return (f'From a similar chat {age} ({best["provider"]}):\n'
                    f'{answer}\n\n— Earlier reply, not a fresh model check.{note}')
        if info["fallback"]:
            return info["fallback"]
        facts = [fact for fact in info["context"] if set(words(fact)) & set(words(question))]
        if facts:
            return "Here’s what you’ve told me:\n"+"\n".join("• "+s for s in facts[:5])
        if q in ("help","what can you do"):
            return ("I’m WOOD. I answer offline using what I’ve learned from your Ollama and API chats. "
                    "Talk to any model, then ask me a similar question in WOOD Local — or teach me directly "
                    "with “Teach WOOD: question => answer” or in Memory → WOOD Local.")
        return UNKNOWN

    def routes(self):
        router = APIRouter(prefix="/wood")

        @router.get("")
        def lessons(offset: int = 0, query: str = ""):
            if not 0<=offset<=100000 or len(query)>160:
                raise ModelError("invalid_request")
            with self.store.connect() as db:
                self.prepare(db)
                params=(query,query)
                where=" where instr(lower(question),lower(?)) or instr(lower(answer),lower(?))"
                count=db.execute("select count(*) from wood_examples"+where,params).fetchone()[0]
                rows=db.execute("select id,question,answer,category,provider,updated from wood_examples"+
                                where+" order by case when provider='owner' then 0 else 1 end, updated desc limit 15 offset ?",
                                (*params,offset))
                return {"count":count,"items":[dict(r) for r in rows],"learning":self.memory.learning_enabled()}

        @router.post("")
        def teach(body: Lesson):
            key=str(body.id) if body.id else None
            with self.store.connect() as db:
                db.execute("begin immediate")
                if key and not db.execute("select 1 from wood_examples where id=?",(key,)).fetchone():
                    raise ModelError("lesson_missing",404)
                if not remember(db,body.question,body.answer,"owner",key=key):
                    raise ModelError("invalid_lesson")
            return {"saved":True}

        @router.delete("/{key}")
        def forget(key: UUID):
            with self.store.connect() as db:
                db.execute("delete from wood_examples where id=?",(str(key),))
            return {"deleted":True}

        @router.delete("")
        def clear():
            with self.store.connect() as db:
                db.execute("delete from wood_examples where conversation_id is not null")
                db.execute("insert or replace into wood_meta values('history_imported','1')")
            return {"cleared":True}

        return router
