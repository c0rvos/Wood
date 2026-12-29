"""Loopback client authentication and optional single-owner Supabase sessions."""
import asyncio
from dataclasses import dataclass, field
from secrets import token_urlsafe
from time import monotonic
from uuid import UUID

import httpx
from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field, SecretStr

from backend.config import Settings
from backend.providers.models import ModelError

COOKIE = "wood_session"


class SignIn(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=512)


@dataclass
class Session:
    user_id: str
    access: str = field(default="", repr=False)
    refresh: str = field(default="", repr=False)
    expires: float = 0
    deadline: float = field(default_factory=lambda: monotonic() + 43200)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)


class Sessions:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.active: dict[str, Session] = {}
        self.local = Session("local")

    async def _auth(self, route: str, *, access="", body=None):
        headers = {"apikey": self.settings.supabase_publishable_key.get_secret_value()}
        if access:
            headers["Authorization"] = f"Bearer {access}"
        try:
            async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
                response = await client.request("POST" if body is not None else "GET",
                    f"{self.settings.supabase_url}/auth/v1/{route}", headers=headers, json=body)
            if response.status_code == 429:
                raise ModelError("auth_rate_limit", 429)
            if 400 <= response.status_code < 500:
                raise ModelError("invalid_session", 401)
            response.raise_for_status()
            return response.json() if response.content else {}
        except (ValueError, httpx.HTTPError):
            raise ModelError("auth_unavailable", 503) from None

    async def exchange(self, grant: str, body: dict) -> Session:
        tokens = await self._auth("token?grant_type=" + grant, body=body)
        # Validate with the issuing server. Neither browser identity nor unverified claims are trusted.
        user = await self._auth("user", access=tokens["access_token"])
        if UUID(user["id"]) != self.settings.supabase_owner_id:
            raise ModelError("invalid_session", 401)
        return Session(user_id=user["id"], access=tokens["access_token"], refresh=tokens["refresh_token"],
                       expires=monotonic() + int(tokens["expires_in"]) - 60)

    async def require(self, request: Request) -> Session:
        if not self.settings.supabase_url:
            return self.local
        sid = request.cookies.get(COOKIE, "")
        session = self.active.get(sid)
        if not session or session.deadline <= monotonic():
            self.active.pop(sid, None)
            raise ModelError("sign_in_required", 401)
        async with session.lock:
            if session.expires <= monotonic():
                try:
                    new = await self.exchange("refresh_token", {"refresh_token": session.refresh})
                except ModelError as exc:
                    if exc.status != 401:
                        raise
                    self.active.pop(sid, None)
                    raise ModelError("sign_in_required", 401) from None
                session.access, session.refresh, session.expires = new.access, new.refresh, new.expires
            if self.active.get(sid) is not session:
                raise ModelError("sign_in_required", 401)
        return session

    def routes(self):
        router = APIRouter(prefix="/api/v1/auth")

        @router.get("/me")
        async def me(request: Request):
            if not self.settings.supabase_url:
                return {"storage": "local", "authenticated": True}
            try:
                await self.require(request)
            except ModelError as exc:
                if exc.status != 401:
                    raise
                return {"storage": "supabase", "authenticated": False}
            return {"storage": "supabase", "authenticated": True}

        @router.post("/sign-in")
        async def login(body: SignIn, request: Request, response: Response):
            if not self.settings.supabase_url:
                raise ModelError("local_only", 403)
            session = await self.exchange("password", {"email": body.email, "password": body.password.get_secret_value()})
            self.active.pop(request.cookies.get(COOKIE, ""), None)
            self.active = {k: v for k, v in self.active.items() if v.deadline > monotonic()}
            sid = token_urlsafe(32)
            self.active[sid] = session
            response.set_cookie(COOKIE, sid, max_age=43200, httponly=True, samesite="strict",
                                secure=request.url.scheme == "https", path="/api")
            return {"storage": "supabase", "authenticated": True}

        @router.post("/sign-out")
        async def logout(request: Request, response: Response):
            session = self.active.pop(request.cookies.get(COOKIE, ""), None)
            response.delete_cookie(COOKIE, path="/api")
            if session:
                try:
                    await self._auth("logout?scope=local", access=session.access, body={})
                except ModelError:
                    pass  # Local session is already invalidated, even when offline.
            return {"signed_out": True}

        return router
