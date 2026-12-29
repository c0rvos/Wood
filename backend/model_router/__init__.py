"""Local-first selection. Provider, privacy and price checks precede every inference."""
import re
from typing import Literal

from pydantic import Field, StrictBool, model_validator

from backend.config import Settings
from backend.database.contracts import Contract
from backend.providers import keys
from backend.providers.models import (
    ChatInput, ModelError, ModelName, Provider, Turn, endpoint, list_models, pricing, LOCAL_ENGINES,
)


class Candidate(Contract):
    provider: Provider
    model: ModelName
    priority: int = Field(default=5, ge=0, le=100)
    context_limit: int | None = Field(default=None, ge=512, le=10_000_000)
    capabilities: list[Literal["chat", "coding", "reasoning", "long_context"]] = Field(
        default_factory=lambda: ["chat"], max_length=4)


class PriorTurn(Turn):
    provider: str = Field(max_length=32)
    comparison_model: ModelName | None = None


class Generation(ChatInput):
    mode: Provider | Literal["local"] = "local"
    strategy: Literal["auto", "manual"] = "manual"
    local_only: bool = False
    web_search: StrictBool = False
    job_model: StrictBool = False
    candidates: list[Candidate] = Field(default_factory=list, max_length=12)
    history: list[PriorTurn] = Field(default_factory=list, max_length=12)
    memory_for: list[Provider] = Field(default_factory=list, max_length=20)


class CompareTarget(Contract):
    provider: Provider | Literal["local"]
    model: ModelName


class Comparison(Contract):
    request: Generation
    targets: list[CompareTarget] = Field(min_length=2, max_length=4)

    @model_validator(mode="after")
    def distinct(self):
        if len({(t.provider, t.model) for t in self.targets}) != len(self.targets):
            raise ValueError("Choose distinct models")
        if any(t.provider == "local" and t.model != "WOOD" for t in self.targets):
            raise ValueError("Invalid local model")
        return self


class Selection(Contract):
    provider: str
    model: str
    reason: str
    pricing: str


def context(body: Generation, route: Selection) -> ChatInput:
    return ChatInput(**body.model_dump(exclude={"history","memories","mode","model","strategy",
                                                "local_only","web_search","job_model","candidates","memory_for"}),
        mode=route.provider, model=route.model,
        history=[Turn(question=t.question,answer=t.answer) for t in body.history
                 if t.provider == route.provider and t.comparison_model in (None, route.model)],
        memories=body.memories if route.provider in body.memory_for else [])


def classify(text: str):
    if re.search(r"\b(code|debug|refactor|typescript|python|compile|sql|javascript)\b",text,re.I):
        return "coding"
    if len(text)>4000:
        return "long_context"
    if re.search(r"\b(architect|plan|prove|compare|reason|analyse|analyze)\b",text,re.I):
        return "reasoning"
    return "chat"


def private_text(text: str):
    return bool(re.search(r"(?i)(?:-----begin [^-]*private key|(?:password|api[_ -]?key|access[_ -]?token)"
                          r"\s*(?::|=|\bis\b)\s*['\"]?[^\s'\"]{4,}|(?:sk-|gsk_|ghp_|AIza|AQ\.)[\w-]{15,}"
                          r"|(?:nvapi-|xai-|csk-|fw_|github_pat_)[\w-]{24,}|bearer\s+[a-z0-9._-]{12,})",text))


async def select(body: Generation, settings: Settings, *, comparing=False) -> list[Selection]:
    auto = body.strategy == "auto"
    if not auto and body.mode == "local":
        return [Selection(provider="local",model="WOOD",reason="Local conversation learning",pricing="local")]
    if not auto and not body.model:
        raise ModelError("model_missing")
    options = list(body.candidates) if auto else [Candidate(provider=body.mode,model=body.model)]
    if comparing:
        options = [next((c for c in body.candidates if (c.provider,c.model)==(body.mode,body.model)), options[0])]
    elif body.job_model and body.candidates:
        # Job presets fail over only to approved free candidates, before output begins.
        primary = (body.mode, body.model)
        options += [c for c in body.candidates if (c.provider,c.model) != primary]
    need = classify(body.message)
    installed: list[str] = []
    need_ollama = auto or body.mode == "ollama" or any(c.provider == "ollama" for c in options)
    if need_ollama:
        try:
            installed = await list_models("ollama",settings)
        except ModelError:
            if not auto and body.mode == "ollama":
                raise
        if auto and not any(c.provider=="ollama" for c in options):
            options += [Candidate(provider="ollama",model=m) for m in installed
                        if not re.search(r"embed|rerank",m,re.I) and re.fullmatch(r"[\w.:/@-]{1,180}", m)][:12]
    magnitude=[]
    if any(c.provider=="magnitude" for c in options):
        try:
            magnitude=await list_models("magnitude",settings)
        except ModelError:
            if not auto and body.mode == "magnitude":
                raise
    eligible = []
    seen = set()
    for position,c in enumerate(options):
        if (c.provider,c.model) in seen:
            continue
        seen.add((c.provider,c.model))
        local = c.provider in LOCAL_ENGINES
        price = pricing(c.provider,c.model,settings)
        reason = "Manual selection"
        if body.job_model and not auto:
            reason = "Job preset" if (c.provider,c.model)==(body.mode,body.model) else "Approved free model"
        route = Selection(provider=c.provider,model=c.model,pricing=price,reason=reason)
        messages = context(body,route).messages()
        text = "\n".join(m["content"] for m in messages)
        blocked = None
        if c.provider=="magnitude" and c.model not in magnitude:
            blocked="magnitude_missing"
        elif c.provider=="ollama" and c.model not in installed:
            blocked = "ollama_missing"
        elif not local and (body.local_only or private_text(text)):
            blocked = "private_only"
        elif price == "blocked" or ((auto or comparing or body.job_model) and price=="manual_only"):
            blocked = "free_only"
        elif not local and not keys.get(c.provider,settings):
            blocked = "missing_key"
        elif c.context_limit and len(text.encode()) + body.max_tokens + 256 > c.context_limit:
            blocked = "context_limit"
        primary = not body.job_model or (c.provider,c.model)==(body.mode,body.model)
        if blocked:
            if not auto and primary:
                raise ModelError(blocked)
            continue
        if not local:
            try:
                endpoint(c.provider,settings)
            except ModelError:
                if not auto and primary:
                    raise
                continue
        match = need in c.capabilities
        if auto:
            route.reason = ("Installed on this PC" if local else "Approved free provider")
            route.reason += f" · {need.replace('_',' ')}" if match else " · general chat"
        rank = ((0 if (c.provider,c.model)==(body.mode,body.model) else 1), position, 0) \
            if body.job_model and not auto else (not local, not match, c.priority)
        eligible.append((rank,route))
    if not eligible:
        raise ModelError("no_private_model" if body.local_only or private_text(body.message) else "no_eligible_model")
    return [route for _,route in sorted(eligible,key=lambda item:item[0])]
