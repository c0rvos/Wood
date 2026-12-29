"""Developer operations are reachable only from the authenticated desktop window."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from backend.providers.models import ModelError
from . import git, source, tools
from .terminal import Terminal


class WorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["projects","pick","forget","scan","read","edit","git","diff","staged",
                    "init","stage","unstage","commit","terminal","poll","stop","servers",
                    "discover","call","approve","discard"]
    project: str = Field(default="", max_length=32)
    path: str = Field(default="", max_length=450)
    version: str = Field(default="", max_length=64)
    text: str = Field(default="", max_length=source.LIMIT)
    ticket: str = Field(default="", max_length=32)
    server: str = Field(default="", max_length=64)
    tool: str = Field(default="", max_length=200)


class Workspace:
    def __init__(self, directory: Path, owner: str, picker):
        self.directory = directory
        self.projects = source.Projects(directory/f"projects-{owner}.json")
        self.pick = picker
        self.pending = None
        self.discovery = None
        self.terminal = Terminal()
        self.lock = asyncio.Lock()

    def reset(self):
        self.pending = self.discovery = None
        self.terminal.shutdown()

    def preview(self, root, req, server):
        kind = req.action
        if kind=="edit":
            detail = source.edit(root, req.path, req.version, req.text)
        elif kind=="terminal":
            if not req.text.strip() or len(req.text)>8000 or "\0" in req.text:
                raise ModelError("invalid_request")
            detail = req.text
        elif kind in ("discover","call"):
            if not server:
                raise ModelError("mcp_config")
            detail = json.dumps(server, ensure_ascii=False, indent=2)
            if kind=="call":
                if len(req.text)>32000 or not req.tool or not self.discovery:
                    raise ModelError("mcp_changed")
                project, name, config, items = self.discovery
                if (project,name,config)!=(req.project,req.server,server) or req.tool not in items:
                    raise ModelError("mcp_changed")
                try:
                    arguments = json.loads(req.text)
                    if not isinstance(arguments,dict):
                        raise ValueError
                    detail += "\n\n"+req.tool+"\n"+json.dumps(arguments, ensure_ascii=False, indent=2)
                except ValueError:
                    raise ModelError("mcp_arguments") from None
        else:
            detail = git.review(root,kind,req.path,req.text)
        return detail

    def execute(self, root, req):
        if req.action=="edit":
            return source.edit(root,req.path,req.version,req.text,apply=True)
        if req.action=="terminal":
            return self.terminal.start(root,req.text)
        return git.change(root,req.action,req.path,req.text)

    async def dispatch(self, req):
        action = req.action
        if action=="projects":
            return self.projects.all()
        if action=="pick":
            name = req.text.strip()
            if len(name)>100:
                raise ModelError("project_denied")
            if name:
                source.check_name(name)
            folder = await asyncio.to_thread(self.pick)
            return self.projects.add(folder,name) if folder else self.projects.all()
        if action=="forget":
            self.reset()
            return self.projects.save([r for r in self.projects.all() if r["id"]!=req.project])
        if action in ("poll","stop"):
            return self.terminal.poll(req.ticket,action=="stop")
        if action=="discard":
            self.pending = None
            return {}
        approved = action=="approve"
        if approved:
            pending, self.pending = self.pending, None
            if not pending or req.ticket!=pending[0] or monotonic()>pending[1]:
                raise ModelError("review_expired",409)
            req = pending[2]
        root = self.projects.get(req.project)
        if action=="scan":
            if len(req.text)>120:
                raise ModelError("invalid_request")
            return await asyncio.to_thread(source.scan,root,req.text)
        if action=="read":
            return source.document(root,req.path)
        if action=="git":
            return await asyncio.to_thread(git.status,root)
        if action in ("diff","staged"):
            return {"diff":await asyncio.to_thread(git.diff,root,req.path,action=="staged")}
        if action=="servers":
            return list(tools.servers(self.directory))
        info = root.stat()
        server = tools.servers(self.directory).get(req.server) if req.action in ("discover","call") else None
        detail = await asyncio.to_thread(self.preview,root,req,server)
        stamp = (root,info.st_dev,info.st_ino,sha256(detail.encode()).digest())
        if not approved:
            token = uuid4().hex
            self.pending = (token, monotonic()+120, req, stamp)
            return dict(ticket=token, action=req.action, root=str(root), path=req.path, detail=detail)
        if stamp!=pending[3]:
            raise ModelError("review_expired",409)
        if req.action in ("discover","call"):
            if req.action=="discover":
                self.discovery = None
                result = await tools.exchange(root,server)
                self.discovery = (req.project,req.server,server,{t["name"]:t["schema"] for t in result["tools"]})
                return result
            return await tools.exchange(root,server,req.tool,json.loads(req.text),self.discovery[3][req.tool])
        return await asyncio.to_thread(self.execute,root,req)


def routes(workspace):
    router = APIRouter(prefix="/api/v1")

    @router.post("/developer")
    async def developer(body: WorkspaceRequest):
        if not workspace:
            raise ModelError("desktop_required",403)
        async with workspace.lock:
            try:
                return await workspace.dispatch(body)
            except (OSError, ValueError):
                raise ModelError("project_denied") from None
    return router
