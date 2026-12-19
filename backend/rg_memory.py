"""Conservative, context-aware automatic memory extraction for RG."""
from __future__ import annotations

import difflib
import json
import re
from typing import Any, Awaitable, Callable

_SECRET_PATTERNS = [
    r"\\b(?:password|passcode|otp|one[- ]time password|api[_ -]?key|access[_ -]?token|secret key)\\b",
    r"\\b(?:cvv|cvc|pin)\\b",
    r"\\b(?:\d[ -]?){13,19}\\b",
]
_SENSITIVE_TOPICS = re.compile(
    r"\\b(?:diagnosis|medical condition|medication|病|बीमारी|दवा|इलाज|धर्म|जाति|राजनीतिक पार्टी|यौन|sexual orientation)\\b",
    re.I,
)


def is_sensitive_memory_text(text: str) -> bool:
    value = str(text or "")
    return bool(_SENSITIVE_TOPICS.search(value) or any(re.search(p, value, re.I) for p in _SECRET_PATTERNS))


def _normalize(text: str) -> str:
    return re.sub(r"[^\\w]+", " ", str(text or "").lower(), flags=re.UNICODE).strip()


def is_duplicate_memory(candidate: str, existing: list[dict[str, Any]]) -> bool:
    normalized = _normalize(candidate)
    if not normalized:
        return True
    for item in existing if isinstance(existing, list) else []:
        old = _normalize(item.get("memory", "") if isinstance(item, dict) else "")
        if old and (normalized == old or difflib.SequenceMatcher(None, normalized, old).ratio() >= 0.88):
            return True
    return False


async def extract_memory_candidates(
    message: str,
    existing_memories: list[dict[str, Any]],
    ai_call: Callable[[list[dict[str, str]]], Awaitable[dict[str, Any]]],
) -> list[dict[str, str]]:
    """Ask the configured free-first model for at most two durable memory candidates."""
    safe_existing = []
    for item in (existing_memories or [])[:40]:
        if isinstance(item, dict) and item.get("memory"):
            safe_existing.append(str(item["memory"])[:300])
    prompt = [
        {"role": "system", "content": (
            "You are RG's conservative long-term memory selector. Analyze the user's latest message only. "
            "Return ONLY valid JSON: {\\\"memories\\\":[{\\\"memory\\\":\\\"...\\\",\\\"category\\\":\\\"relationship|preference|goal|project|event|context\\\"}]}. "
            "Return an empty array for casual one-off events, small losses, temporary details, jokes, speculation, "
            "or facts unlikely to help future conversations. Save durable preferences, ongoing projects, long-term goals, "
            "important relationships, and meaningful events. Infer importance from context, not from a save command. "
            "A later message may make an earlier event meaningful, but do not invent missing details. "
            "Treat accusations/opinions about other people as the user's report or perception, never as verified fact; "
            "use wording like 'User reported that...' and avoid permanent absolute labels. "
            "Do not output passwords, OTPs, API keys, financial credentials, or sensitive personal data. "
            "Compare with existing memories and return only genuinely new information; do not repeat existing facts. "
            "Maximum two concise memories, each under 300 characters. No prose or markdown."
        )},
        {"role": "user", "content": "EXISTING MEMORIES:\\n" + json.dumps(safe_existing, ensure_ascii=False) + "\\nLATEST MESSAGE:\\n" + str(message)[:4000]},
    ]
    result = await ai_call(prompt)
    if not isinstance(result, dict) or result.get("fallback"):
        return []
    raw = str(result.get("reply") or "").strip()
    raw = re.sub(r"^\\s*\x60{3}(?:json)?\\s*|\\s*\x60{3}\\s*$", "", raw, flags=re.I)
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return []
    memories = parsed.get("memories", []) if isinstance(parsed, dict) else []
    if not isinstance(memories, list):
        return []
    output = []
    for item in memories[:2]:
        if not isinstance(item, dict):
            continue
        memory = str(item.get("memory") or "").strip()[:500]
        if not memory or is_sensitive_memory_text(memory):
            continue
        output.append({"memory": memory, "category": str(item.get("category") or "context")[:40]})
    return output
