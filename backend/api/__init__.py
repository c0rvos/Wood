import asyncio
import logging
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, Request
import os
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, SecretStr, StrictBool
from starlette.exceptions import HTTPException
from starlette.background import BackgroundTask

from backend.auth import require_token
from backend.auth.sessions import Sessions
from backend.api.foundation import foundation, HELP
from backend.database.sqlite import SQLite
from backend.wood import Wood
from backend.model_router import private_text
from backend.config import Settings
from backend.desktop_pet import DesktopPet, Appearance, configure
from backend.companion import Companion, companion_routes
from backend.personal import personal_routes
from backend.control import control_routes
from backend.control.browser import Browser
from backend.control.remote import Remote
from backend.voice import Voice, voice_routes
from backend import backup, developer
from backend.automation import Workflows
from backend.providers import ChatProvider, MockProvider, keys
from backend.providers.models import (
    ChatInput, ENDPOINTS, FREE_CONFIGURABLE, LOCAL_ENGINES, PUBLIC_CATALOGS,
    ModelError, ModelQuery, can_save_free_key, complete, endpoint, list_models, pricing, saved_free_models,
)

logger = logging.getLogger("uvicorn.error")


class CredentialChange(BaseModel):
    provider: keys.Hosted
    key: SecretStr | None
    remove_windows: bool = False
    billing_disabled: StrictBool = False


async def enable_free_chat(provider: keys.Hosted, settings: Settings, new_key: str | None = None):
    if not can_save_free_key(provider, settings):
        raise ModelError("free_only")
    key = new_key or keys.get(provider, settings)
    if not key:
        raise ModelError("missing_key")
    # NVIDIA's public catalog returns models even for a malformed key.
    if provider == "nvidia" and not key.startswith("nvapi-"):
        raise ModelError("invalid_nvidia_key")
    base = endpoint(provider, settings)
    names = await list_models(provider, settings, new_key=key)
    non_chat = re.compile(
        r"embed|rerank|whisper|speech|audio|tts|transcrib|image|video|orpheus|"
        r"moderation|guard|safety|diffusion|flux|imagen|veo-|robotics|"
        r"ocr|text-to-|classification|prompt-shield|music|live\b|lyria|banana|"
        r"computer-use|deep-research|antigravity|^aqa$|^genie-|decision-|decider|"
        r"gliner|calibration|nvclip|detector|riva-translate|starcoder2|cosmos-", re.I)
    chat = [name for name in names if isinstance(name, str)
            and re.fullmatch(r"[\w.:/@-]{1,180}", name, re.ASCII)
            and not private_text(name) and key not in name and not non_chat.search(name)
            and f"{provider}/{name}" not in settings.manual_billable_models]
    if not chat:
        raise ModelError("no_chat_models")
    if new_key is None:
        keys.set_free_catalog(provider, settings, key, base, chat)
    else:
        keys.update(provider, key, free_chat_models=chat, endpoint=base)


class ModelChange(BaseModel):
    models: dict[keys.Provider, keys.ModelName | None]


class AppLaunch(BaseModel):
    app: Literal["notepad", "calculator", "paint"]
    confirmed: Literal[True]


class PetSwitch(BaseModel):
    enabled: StrictBool


class ChatOutput(BaseModel):
    reply: str


def create_app(settings: Settings | None = None, provider: ChatProvider | None = None,
               *, voice: Voice | None = None, picker=None) -> FastAPI:
    settings = settings or Settings()
    provider = provider or MockProvider()
    directory = settings.sqlite_path.parent
    owner = settings.supabase_owner_id or "local"
    memory = Companion(directory / f"pip-{owner}.sqlite3")
    wood_local = None if settings.supabase_url else Wood(SQLite(settings.sqlite_path), memory)
    mobile = None
    if picker and wood_local:
        from backend.mobile import Mobile
        mobile = Mobile(wood_local)
        mobile.settings = settings
    pet = DesktopPet(directory, memory.path if not settings.supabase_url else None)
    pet.in_app = voice is not None
    browser = Browser()
    remote = Remote()
    workspace = developer.Workspace(directory, owner, picker) if picker else None

    async def schedule():
        while True:
            try:
                briefs=await asyncio.to_thread(workflows.tick)
                await workflows.summarize(briefs)
            except (sqlite3.Error, ValueError):
                logger.warning("Routine check failed; retrying in 30 seconds")
            await asyncio.sleep(30)

    @asynccontextmanager
    async def lifespan(_app):
        if pet.flag.exists():
            try:
                pet.enable(True)
            except (OSError, EOFError, RuntimeError):
                logger.warning("Could not restore the desktop companion")
        scheduler = asyncio.create_task(schedule())
        try:
            yield
        finally:
            scheduler.cancel()
            await asyncio.gather(scheduler,return_exceptions=True)
            if workspace:
                workspace.reset()
            if voice:
                voice.shutdown()
            await remote.shutdown()
            if mobile:
                await mobile.stop()
            pet.shutdown()
            browser.shutdown()

    app = FastAPI(title="WOOD", version="1.0.0", lifespan=lifespan)
    app.state.pet = pet
    app.state.workspace = workspace
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def identify(request: Request, call_next):
        request.state.request_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception:
            logger.error("Request failed request_id=%s", request.state.request_id)
            response = error(request, 500, "internal_error")
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers["Cache-Control"] = "no-store"
        return response

    def error(request: Request, status: int, code: str, headers=None):
        return JSONResponse(
            {"error": code, "request_id": request.state.request_id},
            status_code=status,
            headers=headers,
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = {401: "unauthorized", 404: "not_found", 405: "method_not_allowed"}
        return error(request, exc.status_code, code.get(exc.status_code, "request_failed"), exc.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError):
        return error(request, 422, "invalid_request")

    @app.exception_handler(ModelError)
    async def model_error(request: Request, exc: ModelError):
        return error(request, exc.status, exc.code)

    @app.exception_handler(keys.ConfigError)
    async def provider_config_error(request: Request, exc: keys.ConfigError):
        return error(request, 503, exc.code)

    @app.get("/health")
    async def health():
        return {"status": "ok", "name": "WOOD"}

    sessions = Sessions(settings)
    bridge = Depends(require_token(settings.api_token))
    auth = [bridge, Depends(sessions.require)]
    app.include_router(sessions.routes(), dependencies=[bridge])
    app.include_router(foundation(settings,sessions,memory,wood_local),dependencies=auth)
    if mobile:
        mobile.workspace = app
        app.include_router(mobile.routes(), dependencies=auth)
    app.include_router(companion_routes(memory), dependencies=auth)
    app.include_router(personal_routes(memory), dependencies=auth)
    workflows = Workflows(memory,settings if wood_local and not settings.public_origin else None)
    app.include_router(workflows.routes(), dependencies=auth)
    app.include_router(control_routes(directory / f"files-{owner}",browser,remote), dependencies=auth)
    app.include_router(voice_routes(voice), dependencies=auth)
    app.include_router(developer.routes(workspace), dependencies=auth)

    backup_lock = Lock()

    @app.post("/api/v1/backup", dependencies=auth, response_class=FileResponse)
    def download_backup():
        if not picker or not wood_local or settings.public_origin:
            raise ModelError("desktop_required", 403)
        if not backup_lock.acquire(blocking=False):
            raise ModelError("backup_busy", 409)
        try:
            temp = TemporaryDirectory(dir=directory)
            path = Path(temp.name) / "WOOD.wood-backup.zip"
            try:
                backup.create(directory, path, local_database=settings.sqlite_path)
                return FileResponse(path, media_type="application/zip", filename=path.name,
                                    background=BackgroundTask(temp.cleanup))
            except Exception:
                temp.cleanup()
                raise
        except (OSError, sqlite3.Error, ValueError):
            raise ModelError("backup_failed", 500) from None
        finally:
            backup_lock.release()

    @app.get("/api/v1/desktop-pet", dependencies=auth)
    def desktop_pet():
        return pet.status()

    @app.post("/api/v1/desktop-pet", dependencies=auth)
    def toggle_pet(body: PetSwitch):
        try:
            pet.enable(body.enabled)
        except (OSError, EOFError, RuntimeError):
            raise ModelError("pet_unavailable", 503) from None
        return pet.status()

    @app.patch("/api/v1/desktop-pet", dependencies=auth)
    def customize_pet(body: Appearance):
        configure(pet.flag,body)
        return pet.status()

    @app.get("/api/v1/providers", dependencies=auth)
    @app.get("/capabilities", dependencies=auth)
    def capabilities():
        provider_status = keys.status(settings)
        sources, models = provider_status["sources"], provider_status["models"]
        free = settings.free_models.copy()
        for provider, source in sources.items():
            if source in ("windows", "json"):
                free.update(saved_free_models(provider, settings))
        return {
            "groq": bool(models.get("groq") and sources["groq"] != "missing"),
            "groq_model": models.get("groq"),
            "models": models,
            "keys": sources, "vault": keys.win32cred is not None,
            "key_warnings": provider_status["warnings"],
            "windows": os.name == "nt",
            "free_models": sorted(free - settings.manual_billable_models),
            "free_key_providers": sorted(p for p in FREE_CONFIGURABLE if can_save_free_key(p, settings)),
            "free_configurable": sorted(FREE_CONFIGURABLE),
            "public_catalogs": sorted(PUBLIC_CATALOGS),
            "manual_models": sorted(settings.manual_billable_models),
            "custom_endpoint":settings.custom_base_url,
            "cloudflare_configured":bool(settings.cloudflare_account_id),
        }

    @app.post("/api/v1/providers/credentials", dependencies=auth)
    @app.post("/keys", dependencies=auth)
    async def change_key(body: CredentialChange):
        key = body.key.get_secret_value().strip() if body.key is not None else None
        if key is not None and (not keys.valid_key(key) or body.remove_windows):
            raise ModelError("invalid_key")
        if body.billing_disabled:
            if body.remove_windows:
                raise ModelError("invalid_key")
            await enable_free_chat(body.provider, settings, key)
        else:
            keys.update(body.provider, key, remove_windows=body.remove_windows)
        return capabilities()

    @app.patch("/api/v1/providers", dependencies=auth)
    def change_models(body: ModelChange):
        if any(private_text(model) for model in body.models.values() if model):
            raise ModelError("secret_detected")
        keys.update_models(body.models)
        return capabilities()

    @app.post("/api/v1/models", dependencies=auth)
    @app.post("/models", dependencies=auth)
    async def models(body: ModelQuery):
        names = await list_models(body.provider, settings)
        catalog = saved_free_models(body.provider, settings)
        return {"models": names, "registry":[{"provider":body.provider,"model":name,
                 "pricing":pricing(body.provider,name,settings,catalog=catalog),
                 "privacy":"local" if body.provider in LOCAL_ENGINES else "hosted"} for name in names]}

    @app.post("/launch", dependencies=auth)
    def launch(body: AppLaunch):
        if os.name != "nt":
            raise ModelError("app_unavailable")
        import win32api
        target = {"calculator": "calc.exe", "notepad": "notepad.exe", "paint": "mspaint.exe"}[body.app]
        try:
            os.startfile(os.path.join(win32api.GetSystemDirectory(), target))
        except OSError:
            raise ModelError("app_unavailable") from None
        logger.info("Approved app launch: %s", body.app)
        return {"requested": body.app}

    @app.post("/chat", dependencies=auth)
    async def chat(body: ChatInput) -> ChatOutput:
        if body.mode in ENDPOINTS or body.mode in LOCAL_ENGINES:
            if body.mode not in LOCAL_ENGINES and any(private_text(m["content"]) for m in body.messages()):
                raise ModelError("private_only")
            return ChatOutput(reply=await complete(body, settings))
        if body.mode == "local":
            if wood_local:
                return ChatOutput(reply=await asyncio.to_thread(wood_local.answer, body.message, body.history))
            return ChatOutput(reply=HELP)
        return ChatOutput(reply=await provider.reply(body.message))

    return app
