"""Free-first RG router: Groq -> Gemini -> safe 503 fallback.

OpenRouter and paid-provider routing are intentionally absent. Provider keys are
read only from server environment variables and are never returned by status APIs.
"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

ALLOW_PAID_API = False
FALLBACK_MESSAGE = "Abhi AI services busy hain. Kripya kuch der baad dobara try karein."
REQUEST_TIMEOUT_SECONDS = 60.0
DEFAULT_429_COOLDOWN_SECONDS = 60.0
MAX_RETRY_AFTER_SECONDS = 3600.0
TRANSIENT_COOLDOWN_SECONDS = 20.0
AUTH_COOLDOWN_SECONDS = 300.0

# These IDs are fixed in code; Render model env vars cannot silently select another model.
GROQ_FREE_MODEL = "qwen/qwen3.8-27b"
GEMINI_FREE_MODEL = "gemini-3.5-flash-lite"

cooldown_until: dict[str, float] = {}
last_error: dict[str, str | None] = {"groq": None, "gemini": None}
last_success: dict[str, float | None] = {"groq": None, "gemini": None}


class ProviderError(Exception):
    """Sanitized provider failure; never contains response bodies or credentials."""


def _retry_after_seconds(value: str | None) -> float:
    if not value:
        return DEFAULT_429_COOLDOWN_SECONDS
    try:
        return min(max(float(value.strip()), 1.0), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError):
        pass
    try:
        retry_at = parsedate_to_datetime(value)
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        seconds = (retry_at - datetime.now(timezone.utc)).total_seconds()
        return min(max(seconds, 1.0), MAX_RETRY_AFTER_SECONDS)
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_429_COOLDOWN_SECONDS


def _provider_configs() -> list[dict[str, str]]:
    """Only the two approved provider routes can be returned."""
    if ALLOW_PAID_API:
        return []
    configs: list[dict[str, str]] = []
    groq_key = os.getenv("LLM_API_KEY", "").strip()
    if groq_key:
        configs.append({
            "name": "groq",
            "base_url": "https://api.groq.com/openai/v1",
            "model": GROQ_FREE_MODEL,
            "api_key": groq_key,
        })
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        configs.append({
            "name": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
            "model": GEMINI_FREE_MODEL,
            "api_key": gemini_key,
        })
    return configs


async def _ask_provider(
    client: httpx.AsyncClient,
    provider: dict[str, str],
    messages: list[dict[str, Any]],
) -> dict[str, Any]:
    name = provider["name"]
    url = provider["base_url"].rstrip("/") + "/chat/completions"
    try:
        response = await client.post(
            url,
            headers={
                "Authorization": f"Bearer {provider['api_key']}",
                "Content-Type": "application/json",
            },
            json={
                "model": provider["model"],
                "messages": messages,
                "temperature": 0.7,
                "max_tokens": 2048,
            },
        )
    except httpx.TimeoutException as exc:
        cooldown_until[name] = time.monotonic() + TRANSIENT_COOLDOWN_SECONDS
        last_error[name] = "timeout"
        raise ProviderError(f"{name} timeout") from exc
    except httpx.RequestError as exc:
        cooldown_until[name] = time.monotonic() + TRANSIENT_COOLDOWN_SECONDS
        last_error[name] = "network_error"
        raise ProviderError(f"{name} network error") from exc

    if response.status_code == 429:
        wait = _retry_after_seconds(response.headers.get("Retry-After"))
        cooldown_until[name] = time.monotonic() + wait
        last_error[name] = "rate_limited"
        raise ProviderError(f"{name} rate limited")
    if response.status_code in (401, 403):
        cooldown_until[name] = time.monotonic() + AUTH_COOLDOWN_SECONDS
        last_error[name] = f"auth_{response.status_code}"
        raise ProviderError(f"{name} authentication/permission error")
    if response.status_code in (400, 404, 422):
        cooldown_until[name] = time.monotonic() + AUTH_COOLDOWN_SECONDS
        last_error[name] = f"request_{response.status_code}"
        raise ProviderError(f"{name} model/request rejected")
    if response.status_code >= 500:
        cooldown_until[name] = time.monotonic() + TRANSIENT_COOLDOWN_SECONDS
        last_error[name] = f"server_{response.status_code}"
        raise ProviderError(f"{name} server error")
    if response.is_error:
        last_error[name] = f"http_{response.status_code}"
        raise ProviderError(f"{name} request failed")

    try:
        data = response.json()
        answer = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        last_error[name] = "invalid_response"
        raise ProviderError(f"{name} invalid response") from exc
    if not isinstance(answer, str) or not answer.strip():
        last_error[name] = "empty_response"
        raise ProviderError(f"{name} empty response")

    cooldown_until.pop(name, None)
    last_error[name] = None
    last_success[name] = time.time()
    return {
        "reply": answer.strip(),
        "provider": name,
        "model": data.get("model") or provider["model"],
        "usage": data.get("usage", {}),
        "fallback": False,
    }


async def get_ai_response(
    messages: list[dict[str, Any]],
    client: httpx.AsyncClient | None = None,
    preferred_provider: str = "groq",
) -> dict[str, Any]:
    """Try preferred free provider first, then the other available free provider."""
    providers = _provider_configs()
    providers.sort(key=lambda item: 0 if item["name"] == preferred_provider else 1)
    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=httpx.Timeout(REQUEST_TIMEOUT_SECONDS))
    try:
        for provider in providers:
            name = provider["name"]
            if cooldown_until.get(name, 0.0) > time.monotonic():
                continue
            try:
                return await _ask_provider(client, provider, messages)
            except ProviderError:
                continue
    finally:
        if own_client:
            await client.aclose()
    return {
        "reply": FALLBACK_MESSAGE,
        "provider": None,
        "model": None,
        "usage": {},
        "fallback": True,
    }


async def get_ai_reply(messages: list[dict[str, Any]]) -> str:
    """Backward-compatible text-only wrapper."""
    return (await get_ai_response(messages))["reply"]


def provider_status() -> list[dict[str, Any]]:
    """Safe diagnostics; no API keys, raw provider messages, or response bodies."""
    now = time.monotonic()
    configs = {item["name"]: item for item in _provider_configs()}
    result = []
    for name in ("groq", "gemini"):
        config = configs.get(name)
        remaining = max(0, int(cooldown_until.get(name, 0.0) - now))
        result.append({
            "provider": name,
            "configured": bool(config and config.get("api_key")),
            "model": config["model"] if config else None,
            "free_only": True,
            "cooldown_seconds": remaining,
            "state": "cooldown" if remaining else ("ready" if config else "not_configured"),
            "last_error": last_error.get(name),
            "last_success_at": last_success.get(name),
        })
    return result
