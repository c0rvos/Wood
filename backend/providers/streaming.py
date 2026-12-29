"""Normalize Ollama NDJSON and OpenAI-compatible SSE without buffering whole responses."""
import json

import httpx

from backend.providers.models import ModelError, prepare


def token_count(value):
    return value if type(value) is int and 0 <= value < 2**31 else None


async def generate(body, settings, usage):
    url, key, payload = await prepare(body,settings,stream=True)
    local = body.mode == "ollama"
    headers = {"Authorization": "Bearer " + key} if key else {}
    finished = False
    try:
        async with httpx.AsyncClient(trust_env=False,timeout=httpx.Timeout(90,connect=5)) as client:
            async with client.stream("POST",url,headers=headers,json=payload) as response:
                if not response.is_success:
                    reason = {401:"invalid_key",403:"access_denied",404:"model_missing",400:"invalid_options",
                              429:"rate_limit",402:"billing_required"}.get(response.status_code,"provider_error")
                    raise ModelError(reason)
                async for line in response.aiter_lines():
                    if not line or (not local and not line.startswith("data:")):
                        continue
                    raw = line if local else line[5:].strip()
                    if raw == "[DONE]":
                        finished = True
                        break
                    part = json.loads(raw)
                    if part.get("error"):
                        raise ModelError("provider_error")
                    if local:
                        content = part.get("message",{}).get("content")
                        if part.get("done"):
                            finished = True
                            usage.input_tokens = token_count(part.get("prompt_eval_count"))
                            usage.output_tokens = token_count(part.get("eval_count"))
                    else:
                        choice = (part.get("choices") or [{}])[0]
                        content = choice.get("delta",{}).get("content")
                        finished |= choice.get("finish_reason") is not None
                        stats = part.get("usage")
                        if stats:
                            usage.input_tokens = token_count(stats.get("prompt_tokens"))
                            usage.output_tokens = token_count(stats.get("completion_tokens"))
                    if isinstance(content,str) and content:
                        yield content
                    if local and finished:
                        break
        if not finished:
            raise ModelError("incomplete_response")
    except httpx.TimeoutException:
        raise ModelError("model_timeout") from None
    except httpx.HTTPError:
        raise ModelError("ollama_offline" if local else "provider_offline") from None
    except (ValueError,AttributeError,IndexError,TypeError):
        raise ModelError("invalid_response") from None
