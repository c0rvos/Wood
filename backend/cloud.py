"""Owner-only HTTPS gateway for a single hosted WOOD instance."""
from collections import deque
from pathlib import Path
import re
from time import monotonic

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.responses import HTMLResponse, Response
from starlette.staticfiles import StaticFiles

from backend.api import create_app
from backend.config import Settings

PUBLIC = Path(__file__).resolve().parents[1]/"frontend"/"dist"
ROUTES = re.compile(
    r"/api/v1/(?:auth/(?:me|sign-in|sign-out)|tasks|agent/runs|conversations|settings|usage|"
    r"routing/preview|chat(?:/stream|/compare)?|memories|companion|calendar(?:/import|/export)?|"
    r"notifications|knowledge|workflows(?:/unread|/tasks)?|models|(?:tasks|agent/runs|calendar|knowledge)/[a-f0-9-]{36}|"
    r"conversations/[a-f0-9-]{36}(?:/messages)?|memories/[\w-]{1,64})")
SECURITY = {
    "Content-Security-Policy":"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer",
    "Permissions-Policy":"camera=(), geolocation=(), display-capture=()",
    "Strict-Transport-Security":"max-age=31536000",
}


class Cloud:
    def __init__(self,settings,assets=PUBLIC):
        if not settings.supabase_url or not settings.public_origin or settings.manual_billable_models:
            raise RuntimeError("Cloud requires an HTTPS origin, Supabase owner and no billable overrides.")
        self.origin = settings.public_origin
        self.auth = b"Bearer "+settings.api_token.get_secret_value().encode()
        self.api = create_app(settings.model_copy(update={"allowed_origins":[]}))
        self.files = StaticFiles(directory=assets)
        self.index = (assets/"index.html").read_text("utf8").replace(
            "<head>",'<head><meta name="wood-cloud" content="true">')
        self.logins = deque()

    async def __call__(self, scope, receive, send):
        if scope["type"]=="lifespan":
            return await self.api(scope,receive,send)
        if scope["type"]!="http":
            return await send({"type":"websocket.close","code":1008})
        headers = Headers(scope=scope)
        path,method = scope["path"],scope["method"]
        async def secure(message):
            if message["type"]=="http.response.start":
                response_headers=message["headers"]
                response_headers.extend((k.lower().encode(),v.encode()) for k,v in SECURITY.items())
                if path.startswith("/assets/") and message["status"]==200:
                    response_headers.append((b"cache-control",b"public, max-age=31536000, immutable"))
                elif not any(k==b"cache-control" for k,_ in response_headers):
                    response_headers.append((b"cache-control",b"no-store"))
            await send(message)

        def deny(code=403):
            return Response(status_code=code)(scope,receive,secure)
        if path=="/health" and method=="GET":
            return await Response("ok")(scope,receive,secure)
        if scope["scheme"]!="https" or "https://"+headers.get("host","")!=self.origin:
            return await deny()
        if path.startswith("/api/"):
            if (not (ROUTES.fullmatch(path) or (path=="/api/v1/providers" and method=="GET"))
                    or headers.get("x-wood-client")!="local" or method not in ("GET","POST","PATCH","DELETE")
                    or headers.get("origin",self.origin if method=="GET" else "")!=self.origin):
                return await deny()
            if method in ("POST","PATCH"):
                length=headers.get("content-length","")
                if not re.fullmatch(r"\d{1,7}",length) or int(length)>2_000_000 or "transfer-encoding" in headers:
                    return await deny(413)
                if headers.get("content-type","").split(";")[0]!="application/json":
                    return await deny(415)
            if path=="/api/v1/auth/sign-in":
                now=monotonic()
                while self.logins and self.logins[0]<now-60:
                    self.logins.popleft()
                if len(self.logins)>=10:
                    return await deny(429)
                self.logins.append(now)
            forwarded=[(k,v) for k,v in scope["headers"] if k.lower()!=b"authorization"]
            forwarded.append((b"authorization",self.auth))
            return await self.api({**scope,"headers":forwarded},receive,secure)
        if method!="GET":
            return await deny(405)
        if path in ("/","/index.html"):
            return await HTMLResponse(self.index)(scope,receive,secure)
        try:
            return await self.files(scope,receive,secure)
        except HTTPException:
            return await deny(404)


def build():
    return Cloud(Settings())
