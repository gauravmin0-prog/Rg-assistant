"""Free-first AI router for RG Assistant.

Only Groq and Gemini free-tier endpoints plus OpenRouter's fixed openrouter/free
router are allowed. No paid model IDs or paid fallbacks are used. Provider quotas
and account billing settings must still be checked by the owner.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx


# Hard lock: do not enable paid or unapproved providers from environment variables.
ALLOW_PAID_API = False

FALLBACK_MESSAGE = (
    "Abhi AI services busy hain. Kripya kuch der baad dobara try karein."
)

REQUEST_TIMEOUT_SECONDS = 15.0
DEFAULT_429_COOLDOWN_SECONDS = 60.0
MAX_RETRY_AFTER_SECONDS = 3600.0

# In-memory cooldowns. These reset when the Python process restarts.
cooldown_until: dict[str, float] = {}


class ProviderError(Exception):
    """Expected provider/API failure."""


def _retry_after_seconds(value: str | None) -> float:
    """Parse Retry-After as seconds or an HTTP date."""
    if not value:
        return DEFAULT_429_COOLDOWN_SECONDS

    try:
        seconds = float(value.strip())
        return min(max(seconds, 1.0), MAX_RETRY_AFTER_SECONDS)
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
    """Return only explicitly approved provider endpoints, in fallback order."""
    if ALLOW_PAID_API:
        # Fail closed if this security constant is ever changed accidentally.
        return []

    configs: list[dict[str, str]] = []

    groq_key = os.getenv("LLM_API_KEY", "").strip()
    if groq_key:
        configs.append(
            {
                "name": "groq",
                "base_url": "https://api.groq.com/openai/v1",
                "model": os.getenv("LLM_MODEL", "llama-3.3-70b-versatile").strip(),
                "api_key": groq_key,
            }
        )

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        configs.append(
            {
                "name": "gemini",
                "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
                "model": os.getenv("GEMINI_CHAT_MODEL", "gemini-2.5-flash").strip(),
                "api_key": gemini_key,
            }
        )

    # Strict free-only route: model is fixed; paid model IDs cannot be configured here.
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if openrouter_key:
        configs.append({
            "name": "openrouter_free",
            "base_url": "https://openrouter.ai/api/v1",
            "model": "openrouter/free",
            "api_key": openrouter_key,
        })
    return configs


async def _ask_provider(
    client: httpx.AsyncClient,
    provider: dict[str, str],
    messages: list[dict[str, Any]],
) -> str:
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
                "max_tokens": 500,
            },
        )
    except httpx.TimeoutException as exc:
        cooldown_until[name] = time.monotonic() + 15.0
        raise ProviderError(f"{name} request timed out") from exc
    except httpx.RequestError as exc:
        cooldown_until[name] = time.monotonic() + 15.0
        raise ProviderError(f"{name} network error") from exc

    if response.status_code == 429:
        wait_seconds = _retry_after_seconds(response.headers.get("Retry-After"))
        cooldown_until[name] = time.monotonic() + wait_seconds
        raise ProviderError(f"{name} rate limited; cooldown {wait_seconds:.0f}s")

    if response.status_code >= 500:
        cooldown_until[name] = time.monotonic() + 30.0
        raise ProviderError(f"{name} server error ({response.status_code})")

    if response.is_error:
        # Do not include response body or headers: they may contain sensitive data.
        raise ProviderError(f"{name} request failed ({response.status_code})")

    try:
        data = response.json()
        answer = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise ProviderError(f"{name} returned an invalid response") from exc

    if not isinstance(answer, str) or not answer.strip():
        raise ProviderError(f"{name} returned an empty response")

    cooldown_until.pop(name, None)
    return answer.strip()


async def get_ai_response(messages: list[dict[str, Any]]) -> dict[str, Any]:
    """Try Groq, then Gemini; return reply metadata or a safe fallback."""
    providers = _provider_configs()
    timeout = httpx.Timeout(REQUEST_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        for provider in providers:
            name = provider["name"]
            if cooldown_until.get(name, 0.0) > time.monotonic():
                continue
            try:
                url = provider["base_url"].rstrip("/") + "/chat/completions"
                response = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {provider['api_key']}",
                        "Content-Type": "application/json",
                        **({"HTTP-Referer": "https://rg-assistant-web.onrender.com", "X-Title": "RG Assistant"} if name == "openrouter_free" else {}),
                    },
                    json={
                        "model": provider["model"],
                        "messages": messages,
                        "temperature": 0.7,
                        "max_tokens": 500,
                    },
                )
                if response.status_code == 429:
                    wait_seconds = _retry_after_seconds(response.headers.get("Retry-After"))
                    cooldown_until[name] = time.monotonic() + wait_seconds
                    raise ProviderError(f"{name} rate limited")
                if response.status_code >= 500:
                    cooldown_until[name] = time.monotonic() + 30.0
                    raise ProviderError(f"{name} server error")
                if response.is_error:
                    raise ProviderError(f"{name} request failed ({response.status_code})")
                try:
                    data = response.json()
                    answer = data["choices"][0]["message"]["content"]
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    raise ProviderError(f"{name} returned an invalid response") from exc
                if not isinstance(answer, str) or not answer.strip():
                    raise ProviderError(f"{name} returned an empty response")
                cooldown_until.pop(name, None)
                return {
                    "reply": answer.strip(),
                    "provider": name,
                    "model": data.get("model") or provider["model"],
                    "usage": data.get("usage", {}),
                    "fallback": False,
                }
            except httpx.TimeoutException:
                cooldown_until[name] = time.monotonic() + 15.0
            except httpx.RequestError:
                cooldown_until[name] = time.monotonic() + 15.0
            except ProviderError:
                continue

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
    """Safe status for dashboards; never exposes credentials."""
    now = time.monotonic()
    result = []
    for name in ("groq", "gemini", "openrouter_free"):
        config = next((p for p in _provider_configs() if p["name"] == name), None)
        result.append({
            "provider": name,
            "configured": bool(config and config["model"] and config["api_key"]),
            "model": (config["model"] if config else ("openrouter/free" if name == "openrouter_free" else None)),
            "free_only": True,
            "cooldown_seconds": max(0, int(cooldown_until.get(name, 0.0) - now)),
        })
    return result
