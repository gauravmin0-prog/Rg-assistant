"""Conservative, context-aware automatic memory extraction for RG."""
from __future__ import annotations
import difflib
import json
import re
from typing import Any, Awaitable, Callable

# Deterministic conversational tone hint; this is not a diagnosis and is never stored.
_EMOTION_TERMS = {
    "frustrated": ("pareshan", "परेशान", "gussa", "गुस्सा", "irritat", "चिढ़", "काम नहीं कर", "nahi chal", "not working"),
    "sad": ("udaas", "उदास", "dukhi", "दुखी", "dard", "दर्द", "rona", "रोना", "akela", "अकेला", "toot gaya", "टूट गया"),
    "urgent": ("jaldi", "जल्दी", "urgent", "तुरंत", "abhi", "अभी", "emergency", "आपात"),
    "technical": ("error", "bug", "code", "deploy", "api", "server", "github", "render", "cloudflare", "database", "syntax"),
}

def classify_conversation_context(message: str) -> str:
    """Return a conservative response-style label from explicit wording only."""
    value = str(message or "").lower()
    for label in ("urgent", "frustrated", "sad", "technical"):
        if any(term in value for term in _EMOTION_TERMS[label]):
            return label
    return "general"

def context_style_instruction(message: str) -> str:
    label = classify_conversation_context(message)
    styles = {
        "urgent": "The user signals urgency: give the safest immediate next step first, in short clear language.",
        "frustrated": "The user may be frustrated: acknowledge the obstacle briefly, stay calm, and give one practical next step without blame.",
        "sad": "The user expresses sadness: respond gently and respectfully; do not diagnose or assume more than they said.",
        "technical": "This is a technical context: be precise, stepwise, and explicit about what is verified versus unverified.",
        "general": "Use the normal warm, clear, concise RG tone.",
    }
    return styles[label]

_SECRET_PATTERNS = [
    r"\b(?:password|passcode|otp|one[- ]time password|api[_ -]?key|access[_ -]?token|secret key)\b",
    r"\b(?:cvv|cvc|pin)\b",
    r"\b(?:\d[ -]?){13,19}\b",
]
_SENSITIVE_TOPICS = re.compile(
    r"\b(?:diagnosis|medical condition|medication|sexual orientation)\b|(?:बीमारी|दवा|इलाज|धर्म|जाति|राजनीतिक पार्टी|यौन)",
    re.I,
)

def extract_explicit_relation(message: str) -> tuple[str, str, str] | None:
    """Extract only a small set of explicit, first-person friendship statements."""
    value = str(message or "").strip()
    patterns = [
        (r"^([\\w\\u0900-\\u097f .'-]{2,80}?)\\s+(?:mera|मेरे|मेरा)\\s+(?:dost|दोस्त|friend)\\s+(?:hai|है)[.!। ]*$", "friend"),
        (r"^([\\w\\u0900-\\u097f .'-]{2,80}?)\\s+is\\s+my\\s+friend[.! ]*$", "friend"),
    ]
    for pattern, relation in patterns:
        match = re.match(pattern, value, re.I)
        if match:
            name = re.sub(r"\\s+", " ", match.group(1)).strip(" .-'")
            if 1 < len(name) <= 80 and not re.search(r"\\d|@|https?://", name, re.I):
                return ("मैं", relation, name)
    return None

def is_sensitive_memory_text(text: str) -> bool:
    value = str(text or "")
    return bool(_SENSITIVE_TOPICS.search(value) or any(re.search(p, value, re.I) for p in _SECRET_PATTERNS))

def _normalize(text: str) -> str:
    return re.sub(r"[^\w]+", " ", str(text or "").lower(), flags=re.UNICODE).strip()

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
    recent_context: list[dict[str, str]] | None = None,
) -> list[dict[str, str]]:
    """Ask the configured free-first model for at most two durable memory candidates."""
    safe_existing = []
    for item in (existing_memories or [])[:40]:
        if isinstance(item, dict) and item.get("memory"):
            safe_existing.append({"id": str(item.get("id") or ""), "memory": str(item["memory"])[:300], "category": str(item.get("category") or "context")})
    safe_context = []
    for item in (recent_context or [])[-8:]:
        if isinstance(item, dict) and item.get("content"):
            safe_context.append({"role": str(item.get("role") or "user"), "content": str(item["content"])[:1000]})
    prompt = [
        {"role": "system", "content": (
            "You are RG's conservative long-term memory selector. Analyze the latest user message together with recent conversation context. "
            "Return ONLY valid JSON: {\"memories\":[{\"action\":\"new|update\",\"existing_id\":\"existing memory id for update, otherwise empty\",\"memory\":\"...\",\"category\":\"relationship|preference|goal|project|event|context\"}]}. "
            "Return an empty array for casual one-off events, small losses, temporary details, jokes, speculation, "
            "or facts unlikely to help future conversations. Save durable preferences, ongoing projects, long-term goals, "
            "important relationships, and meaningful events. Infer importance from context, not from a save command. "
            "If the latest message adds significance to an earlier event (for example, a lost note later identified by a meaningful serial number), "
            "connect the details and save one concise combined memory. If an existing memory clearly describes the same event/person/project, return action=update and its exact existing_id, rewriting it as one concise complete memory. Never invent missing details. "
            "Treat accusations/opinions about other people as the user's report or perception, never as verified fact; "
            "use wording like 'User reported that...' and avoid permanent absolute labels. "
            "Do not output passwords, OTPs, API keys, financial credentials, or sensitive personal data. "
            "Compare with existing memories and return only genuinely new information; do not repeat existing facts. "
            "Maximum two concise memories, each under 300 characters. No prose or markdown."
        )},
        {"role": "user", "content": (
            "EXISTING MEMORIES:\n" + json.dumps(safe_existing, ensure_ascii=False)
            + "\nRECENT CONVERSATION:\n" + json.dumps(safe_context, ensure_ascii=False)
            + "\nLATEST MESSAGE:\n" + str(message)[:4000]
        )},
    ]
    result = await ai_call(prompt)
    if not isinstance(result, dict) or result.get("fallback"):
        return []
    raw = str(result.get("reply") or "").strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = raw.split("\n", 1)[-1]
    if raw.endswith(fence):
        raw = raw[:-3].strip()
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
        action = "update" if item.get("action") == "update" else "new"
        existing_id = str(item.get("existing_id") or "").strip()[:80] if action == "update" else ""
        if action == "update" and not existing_id:
            continue
        output.append({"action": action, "existing_id": existing_id, "memory": memory, "category": str(item.get("category") or "context")[:40]})
    return output
