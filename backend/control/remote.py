"""Short-lived HTTPS LAN request queue. Only the authenticated loopback API can approve."""
import asyncio
import base64
from contextlib import nullcontext
from io import BytesIO
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
import secrets
import socket
from tempfile import TemporaryDirectory
from time import monotonic
from typing import Literal
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
import qrcode
import uvicorn

from backend.providers.models import ModelError
from backend.tls import certificate
from .desktop import MediaAction, media

PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
PHONE = Path(__file__).with_name("remote.html")
HEADERS = {
    "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Content-Security-Policy": "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; "
                               "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
}


def private_ip(host):
    return any(IPv4Address(host) in network for network in PRIVATE)


def addresses():
    try:
        return sorted({host for host in socket.gethostbyname_ex(socket.gethostname())[2] if private_ip(host)})
    except OSError:
        return []


class OwnerAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    session: UUID
    action: Literal["start", "check", "pair", "approve", "reject", "stop"]
    address: IPv4Address | None = None
    code: str = Field(default="", pattern=r"^[0-9]{6}$")
    request: UUID | None = None


class GuestAction(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["join", "check", "quieter", "louder", "mute", "play_pause", "disconnect"]
    token: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]{43}$")


class Listener(uvicorn.Server):
    # The main WOOD server owns process signals.
    def capture_signals(self):
        return nullcontext()


class Session:
    def __init__(self, session, url, fingerprint="", directory=None):
        self.session, self.url = session, url
        self.fingerprint = fingerprint
        self.directory = directory
        self.peer = self.token = self.code = None
        self.paired = self.stopped = False
        self.pending = None
        self.result = ""
        self.attempts = 0
        self.deadline = monotonic()+120
        self.heartbeat = monotonic()+20
        self.next_request = 0
        image = BytesIO()
        qrcode.make(url).save(image, format="PNG")
        self.qr = base64.b64encode(image.getvalue()).decode("ascii")

    def close(self):
        self.stopped = True
        if self.directory:
            try:
                self.directory.cleanup()
            except OSError:
                pass
            self.directory = None

    def active(self):
        now = monotonic()
        if self.pending and now >= self.request_expiry:
            self.pending, self.result = None, "expired"
        return not self.stopped and now < min(self.deadline, self.heartbeat)

    def owner(self, body: OwnerAction):
        if self.session != body.session or not self.active():
            raise ModelError("remote_expired", 409)
        self.heartbeat = monotonic()+20
        if body.action == "stop":
            self.stopped = True
            return {"state": "off"}
        if body.action == "pair":
            if not self.code or not secrets.compare_digest(self.code, body.code):
                self.attempts += 1
                if self.attempts >= 3:
                    self.stopped = True
                raise ModelError("pairing_code", 409)
            self.code, self.paired = None, True
            self.deadline = monotonic()+900
        if body.action in ("approve", "reject"):
            if not self.paired or not self.pending or body.request != self.pending["id"]:
                raise ModelError("remote_changed", 409)
            command, self.pending = self.pending["action"], None
            self.result = "rejected"
            if body.action == "approve":
                self.result = "failed"
                media(MediaAction(action=command, confirmed=True))
                self.result = "approved"
        result = {"state": "paired" if self.paired else "verify" if self.peer else "waiting",
                  "seconds": int(self.deadline-monotonic()), "peer": self.peer,
                  "pending": self.pending, "result": self.result, "fingerprint": self.fingerprint}
        if body.action == "start":
            result.update(url=self.url, qr=self.qr)
        return result

    def guest(self, peer, body: GuestAction):
        if not self.active():
            raise ValueError
        if body.action == "join" and not self.peer:
            self.peer, self.token = peer, secrets.token_urlsafe(32)
            self.code = f"{secrets.randbelow(1000000):06d}"
            return {"token": self.token, "code": self.code}
        if self.peer != peer or not secrets.compare_digest(self.token, body.token):
            raise ValueError
        if body.action == "disconnect":
            self.stopped = True
            return {"state": "off"}
        if body.action != "check":
            if not self.paired or self.pending or monotonic() < self.next_request:
                raise ValueError
            MediaAction(action=body.action, confirmed=True)  # validate against the local allowlist
            self.pending = {"id": uuid4(), "action": body.action}
            self.request_expiry = monotonic()+30
            self.next_request = monotonic()+1
            self.result = "pending"
        return {"state": "paired" if self.paired else "verify", "result": self.result}

    async def respond(self, request):
        # This listener serves just a fixed page and one endpoint. No proxy, cookies or local routes.
        peer = request.client.host
        if (not self.active() or not private_ip(peer) or request.url.path != "/"
                or request.url.scheme != "https" or "https://"+request.headers.get("host", "") != self.url):
            raise ValueError
        if request.method == "GET":
            # The fingerprint is public certificate metadata, never a private key.
            page = PHONE.read_text(encoding="utf8").replace("{{FINGERPRINT}}", self.fingerprint)
            return HTMLResponse(page, headers=HEADERS)
        if (request.method != "POST" or request.headers.get("origin") != self.url
                or request.headers.get("content-type") != "application/json"
                or "transfer-encoding" in request.headers
                or not 0 < int(request.headers.get("content-length", 0)) <= 256):
            raise ValueError
        data = GuestAction.model_validate_json(await asyncio.wait_for(request.body(), 3))
        return JSONResponse(self.guest(peer, data), headers=HEADERS)

    async def __call__(self, scope, receive, send):
        try:
            response = await self.respond(Request(scope, receive))
        except (ValueError, TimeoutError):
            response = JSONResponse({"error": "unavailable"}, status_code=403, headers=HEADERS)
        await response(scope, receive, send)


class Remote:
    def __init__(self):
        self.current = self.task = None

    async def _serve(self, session, sock, config):
        server = Listener(config)
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while session.active() and not task.done():
                await asyncio.sleep(.25)
        finally:
            session.stopped = server.should_exit = True
            try:
                await task
            except Exception:
                # The listener is already closing; never open a plaintext fallback.
                pass
            finally:
                sock.close()
                session.close()
                if session is self.current:
                    self.current = None

    def control(self, body: OwnerAction):
        if body.action == "start":
            if self.current and self.current.active():
                raise ModelError("remote_busy", 409)
            host = str(body.address)
            if host not in addresses():
                raise ModelError("remote_unavailable")
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            directory = None
            session = None
            try:
                sock.bind((host, 0))
                sock.listen(8)
                directory = TemporaryDirectory()
                root = Path(directory.name)
                fingerprint = certificate(host, root)
                url = f"https://{host}:{sock.getsockname()[1]}"
                session = Session(body.session, url, fingerprint, directory)
                config = uvicorn.Config(session, interface="asgi3", lifespan="off", ws="none",
                    ssl_certfile=str(root/"cert"), ssl_keyfile=str(root/"key"), proxy_headers=False,
                    access_log=False, log_config=None, limit_concurrency=10, timeout_keep_alive=2,
                    timeout_graceful_shutdown=1)
                # Load and validate TLS before reporting a successful start.
                config.load()
                self.current = session
                self.task = asyncio.create_task(self._serve(session, sock, config))
            except Exception:
                if session is self.current:
                    self.current = None
                if directory:
                    directory.cleanup()
                sock.close()
                raise ModelError("remote_unavailable", 503) from None
        if not self.current:
            raise ModelError("remote_expired", 409)
        return self.current.owner(body)

    async def shutdown(self):
        if self.current:
            self.current.stopped = True
        try:
            if self.task:
                await self.task
        finally:
            if self.current:
                self.current.close()
                self.current = None
            self.task = None
