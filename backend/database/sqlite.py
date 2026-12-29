import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone

from backend.providers.models import ModelError
from backend import wood

SCHEMA = """
create table if not exists conversations(
    id text primary key,title text not null,revision integer not null,updated_at text not null);
create table if not exists messages(
    conversation_id text references conversations on delete cascade,seq integer,turn_id text,
    question text,answer text,provider text,label text,
    primary key(conversation_id,seq),unique(conversation_id,turn_id));
create table if not exists settings(id integer primary key, profile text not null);
create table if not exists illustrations(
    turn_id text primary key, conversation_id text not null, png blob not null,
    foreign key(conversation_id,turn_id) references messages(conversation_id,turn_id) on delete cascade);
create table if not exists usage(
    created_at text, provider text, model text, status text, elapsed_ms integer,
    input_tokens integer, output_tokens integer);
"""


def now():
    return datetime.now(timezone.utc).isoformat()


class SQLite:
    """Each local install has exactly one owner. Cloud identities never use this store."""
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db:
            db.executescript(SCHEMA+wood.SCHEMA)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            db.execute("pragma foreign_keys=on")
            with db:
                yield db

    def summaries(self, offset):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                "select * from conversations order by updated_at desc,id limit 100 offset ?", (offset,))]

    def messages(self, cid, offset):
        with self.connect() as db:
            return [dict(r) for r in db.execute(
                """select turn_id,question,answer,provider,label from messages
                   where conversation_id=? order by seq limit 100 offset ?""", (cid,offset))]

    def append(self, cid, expected, turns, *, learn=False, picture=None):
        with self.connect() as db:
            db.execute("begin immediate")
            if expected == 0:
                db.execute("insert or ignore into conversations values (?,?,0,?)",
                           (cid, turns[0]["question"][:100], now()))
            row = db.execute("select revision from conversations where id=?", (cid,)).fetchone()
            if not row or row[0] != expected:
                existing = db.execute("""select turn_id,question,answer,provider,label from messages
                    where conversation_id=? and seq>? order by seq limit ?""", (cid, expected, len(turns)))
                if [dict(x) for x in existing] == turns:
                    return expected + len(turns)
                raise ModelError("revision_conflict", 409)
            for index, turn in enumerate(turns, expected+1):
                db.execute("""insert into messages values (:cid,:seq,:turn_id,:question,:answer,:provider,:label)""",
                           {**turn, "cid":cid, "seq":index})
                if learn:
                    db.execute("delete from wood_skip where turn_id=?", (turn["turn_id"],))
                    wood.remember(db,turn["question"],turn["answer"],turn["provider"],cid,index)
                else:
                    db.execute("insert or ignore into wood_skip values (?)", (turn["turn_id"],))
            if picture is not None:
                db.execute("insert into illustrations values(?,?,?)",(turns[0]["turn_id"],cid,picture))
            revision = expected + len(turns)
            db.execute("update conversations set revision=?,updated_at=? where id=?", (revision,now(),cid))
            return revision

    def picture(self, turn_id):
        with self.connect() as db:
            row=db.execute("select png from illustrations where turn_id=?",(turn_id,)).fetchone()
            if not row:
                raise ModelError("image_missing",404)
            return row[0]

    def delete(self, cid, revision):
        with self.connect() as db:
            if not db.execute("delete from conversations where id=? and revision=?", (cid,revision)).rowcount:
                raise ModelError("revision_conflict",409)

    def get_profile(self):
        with self.connect() as db:
            row = db.execute("select profile from settings where id=1").fetchone()
            return json.loads(row[0]) if row else None

    def save_profile(self, profile):
        with self.connect() as db:
            db.execute("insert or replace into settings values(1,?)", (json.dumps(profile),))

    def record(self, usage):
        with self.connect() as db:
            db.execute("""insert into usage values(:created_at,:provider,:model,:status,
                           :elapsed_ms,:input_tokens,:output_tokens)""", {**usage, "created_at":now()})

    def usage(self):
        with self.connect() as db:
            return [dict(row) for row in db.execute("""select provider,model,status,elapsed_ms,
                input_tokens,output_tokens from usage order by rowid desc limit 100""")]
