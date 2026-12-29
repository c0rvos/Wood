"""Lifecycle and preferences for the Windows WOOD helper."""
import json
import multiprocessing
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError


class Appearance(BaseModel):
    model_config = ConfigDict(extra="forbid")
    size: int = Field(default=24, ge=16, le=40, multiple_of=8, strict=True)
    alerts: StrictBool = True


def appearance(flag):
    try:
        return Appearance.model_validate_json(flag.with_name("helper.json").read_bytes())
    except FileNotFoundError:
        # Only the badge preference carries over from the former animated character.
        try:
            old = json.loads(flag.with_name("pip.json").read_bytes())
            return Appearance(alerts=old.get("alerts", True)) if isinstance(old, dict) else Appearance()
        except (OSError, ValueError):
            return Appearance()
    except (OSError, ValidationError):
        return Appearance()


def configure(flag, options):
    flag.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=flag.parent, delete=False) as tmp:
        tmp.write(options.model_dump_json().encode())
    try:
        os.replace(tmp.name, flag.with_name("helper.json"))
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def activity(memory_path):
    if not memory_path or not memory_path.exists():
        return None
    try:
        with closing(sqlite3.connect(memory_path, timeout=.05)) as db:
            reviews = db.execute("select count(*) from agent_runs where json_extract(payload,'$.state')='review'").fetchone()[0]
            if reviews:
                return f"{reviews} to review", "runs"
            reports = db.execute("select count(*) from digests where unread=1").fetchone()[0]
            if reports:
                return f"{reports} new report" + ("s" if reports > 1 else ""), "workflows"
    except sqlite3.Error:
        return None


def _run(pipe, flag, memory_path, in_app):
    from backend.helper import Helper
    Helper(pipe, flag, memory_path, in_app).run()


class DesktopPet:
    def __init__(self, directory: Path, memory_path: Path | None = None):
        # Keep the existing opt-in flag and API path across desktop upgrades.
        self.flag = directory / "pip.enabled"
        self.memory_path = memory_path
        self.lock = Lock()
        self.process = self.pipe = None
        self.in_app = False

    def next_panel(self):
        with self.lock:
            if self.pipe and self.pipe.poll():
                try:
                    return self.pipe.recv_bytes(32).decode("ascii")
                except (EOFError, OSError, UnicodeError):
                    return None

    def status(self):
        with self.lock:
            return {"available": os.name == "nt", **appearance(self.flag).model_dump(),
                    "enabled": bool(self.process and self.process.is_alive() and self.flag.exists())}

    def _stop(self):
        if self.process is None:
            return
        self.pipe.close()
        self.process.join(1)
        if self.process.is_alive():
            self.process.terminate()
            self.process.join()
        self.process.close()
        self.process = self.pipe = None

    def shutdown(self):
        with self.lock:
            self._stop()

    def enable(self, enabled: bool):
        with self.lock:
            if not enabled:
                self.flag.unlink(missing_ok=True)
                self._stop()
                return
            if os.name != "nt":
                raise OSError("Requires Windows")
            if self.process and self.process.is_alive() and self.flag.exists():
                return
            self._stop()
            self.flag.parent.mkdir(parents=True, exist_ok=True)
            ctx = multiprocessing.get_context("spawn")
            parent, child = ctx.Pipe()
            proc = ctx.Process(target=_run, args=(child, self.flag, self.memory_path, self.in_app),
                               daemon=True, name="WOOD-Helper")
            try:
                proc.start()
                self.process, self.pipe = proc, parent
            finally:
                child.close()
            try:
                if not parent.poll(6) or parent.recv_bytes() != b"ready":
                    raise OSError("Desktop window failed to start")
                self.flag.touch()
            except (OSError, EOFError):
                self._stop()
                raise
