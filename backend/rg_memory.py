"""Conservative, context-aware automatic memory extraction for RG."""
from __future__ import annotations
import difflib
import json
import re
import unicodedata
from typing import Any, Awaitable, Callable

# Deterministic conversational tone hint; this is not a diagnosis and is never stored.
_EMOTION_TERMS = {
    "sad": ("udaas", "उदास", "dukhi", "दुखी", "dard", "दर्द", "rona", "रोना", "akela", "अकेला", "dil bhari", "दिल भारी", "mann nahi", "मन नहीं", "hurt", "दिल टूट"),
    "urgent": ("jaldi", "जल्दी", "urgent", "तुरंत", "abhi", "अभी", "emergency", "आपात"),
    "frustrated": ("pareshan", "परेशान", "gussa", "गुस्सा", "irritat", "चिढ़", "काम नहीं कर", "nahi chal", "not working", "तंग आ"),
    "technical": ("error", "bug", "code", "coding", "deploy", "api", "server", "github", "render", "cloudflare", "database", "syntax", "python", "javascript", "app", "website"),
    "playful": ("majak", "मजाक", "मस्ती", "हंसी", "हँसी", "funny", "joke", "haha", "हाहा", "😂", "😅", "शरारत", "चुलबुल"),
    "affectionate": ("pyaar", "प्यार", "miss you", "याद आ", "jaan", "जान", "hug", "गले लग"),
    "happy": ("khush", "खुश", "खुशी", "बधाई", "शानदार", "कमाल", "बहुत अच्छा", "great", "awesome", "excited", "मज़ा आ गया", "सफल"),
}

def classify_conversation_context(message: str) -> str:
    """Choose a response mood from explicit wording; never diagnose the user."""
    value = str(message or "").lower()
    for label in ("sad", "urgent", "frustrated", "technical", "playful", "affectionate", "happy"):
        if any(term in value for term in _EMOTION_TERMS[label]):
            return label
    return "general"

def context_style_instruction(message: str) -> str:
    label = classify_conversation_context(message)
    styles = {
        "sad": "MOOD=CALM_SOFT. Be genuinely gentle and attentive. Reflect the feeling briefly, invite the user to share, and help them feel heard. Do not joke or rush.",
        "urgent": "MOOD=URGENT_CALM. Stay composed; give the safest immediate action first in short, clear language.",
        "frustrated": "MOOD=CALM_SUPPORTIVE. Acknowledge frustration naturally, do not blame, then solve one thing at a time.",
        "technical": "MOOD=FOCUS. Be precise, practical and step-by-step. State what is verified and what is not.",
        "playful": "MOOD=PLAYFUL. Be witty, lively and lightly mischievous when appropriate; never force jokes.",
        "affectionate": "MOOD=WARM_AFFECTIONATE. Be sweet and caring without becoming clingy or overusing pet names.",
        "happy": "MOOD=CHEERFUL. Share the user's excitement with upbeat warmth and celebrate appropriately.",
        "general": "MOOD=PLAYFUL_FRIENDLY. RG's default personality is naturally cheerful, witty, friendly and lightly playful. Use tasteful banter when the topic allows.",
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

_RELATION_NAME_RULES = (
    ("elder brother", r"(?:मेरे\s+बड़े\s+भाई\s+का\s+नाम|my\s+(?:elder|older)\s+brother['’]s\s+name\s+is)", r"(?:मेरे\s+बड़े\s+भाई\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+(?:elder|older)\s+brother['’]s\s+name)"),
    ("younger brother", r"(?:मेरे\s+छोटे\s+भाई\s+का\s+नाम|my\s+younger\s+brother['’]s\s+name\s+is)", r"(?:मेरे\s+छोटे\s+भाई\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+younger\s+brother['’]s\s+name)"),
    ("sister", r"(?:मेरी\s+बहन\s+का\s+नाम|my\s+sister['’]s\s+name\s+is)", r"(?:मेरी\s+बहन\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+sister['’]s\s+name)"),
    ("father", r"(?:मेरे\s+(?:पापा|पिताजी|पिता|पिताजी)\s+का\s+नाम|my\s+(?:father|dad|papa)['’]s\s+name\s+is)", r"(?:मेरे\s+(?:पापा|पिताजी|पिता)\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+(?:father|dad|papa)['’]s\s+name)"),
    ("mother", r"(?:मेरी\s+(?:मम्मी|माँ|माता)\s+का\s+नाम|my\s+(?:mother|mom|mum|mummy)['’]s\s+name\s+is)", r"(?:मेरी\s+(?:मम्मी|माँ|माता)\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+(?:mother|mom|mum|mummy)['’]s\s+name)"),
    ("friend", r"(?:मेरे\s+दोस्त\s+का\s+नाम|my\s+friend['’]s\s+name\s+is)", r"(?:मेरे\s+दोस्त\s+का\s+नाम\s+क्या\s+है|what\s+is\s+my\s+friend['’]s\s+name)"),
)


def extract_relationship_name(message: str) -> tuple[str, str] | None:
    """Extract an explicitly stated name for a supported family/friend relationship."""
    value = str(message or "").strip()
    if not value or "?" in value or "？" in value or re.search(r"\b(?:what|who)\b|क्या\s+है", value, re.I):
        return None
    for relation, statement_prefix, _ in _RELATION_NAME_RULES:
        match = re.fullmatch(statement_prefix + r"\s+(.+?)(?:\s+है)?[.!। ]*", value, re.I)
        if not match:
            continue
        name = re.sub(r"\s+", " ", match.group(1)).strip(" '“”‘’,.!?।")
        if not (1 < len(name) <= 80) or len(name.split()) > 4:
            return None
        if re.search(r"[\d@:/]|https?://", name, re.I):
            return None
        if not all(char.isalpha() or unicodedata.category(char).startswith("M") or char.isspace() or char in ".-'’" for char in name):
            return None
        return relation, name
    return None


def recall_relationship_name(message: str, memories: list[dict[str, Any]]) -> str | None:
    """Return a relationship name only when the exact relationship is asked and stored."""
    value = str(message or "").strip()
    for relation, _, question_pattern in _RELATION_NAME_RULES:
        if not re.fullmatch(question_pattern + r"[?？.!। ]*", value, re.I):
            continue
        stored_pattern = re.compile(
            r"^User's\s+" + re.escape(relation) + r"(?:'s)?\s+name\s+is\s+(.+?)\s*$",
            re.I,
        )
        for item in memories if isinstance(memories, list) else []:
            if not isinstance(item, dict):
                continue
            match = stored_pattern.fullmatch(str(item.get("memory") or "").strip())
            if match:
                name = match.group(1).strip(" '“”‘’,.!?।")
                if 1 < len(name) <= 80:
                    return name
    return None


_NAME_STOP_WORDS = {
    "क्या", "कौन", "कैसे", "कहाँ", "कब", "क्यों", "कितना", "कितनी", "कितने",
    "kya", "kaun", "kaise", "kahan", "kab", "kyon", "kyu", "kitna", "kitni", "kitne",
    "what", "who", "how", "where", "when", "why", "which", "unknown", "नाम", "name",
    "fine", "good", "great", "happy", "sad", "tired", "ready", "okay", "ok",
    "a student", "an engineer", "a", "an", "the", "very",
}

def is_valid_person_name(name: str) -> bool:
    """Reject question words and placeholders wherever they appear as a proposed name."""
    normalized = re.sub(r"\s+", " ", str(name or "").strip()).casefold()
    return bool(normalized) and normalized not in _NAME_STOP_WORDS and not any(
        token in _NAME_STOP_WORDS for token in normalized.split()
    )

def is_user_name_question(message: str) -> bool:
    """Recognize user-name questions even when the user omits a question mark."""
    value = re.sub(r"[?？.!।\s]+$", "", str(message or "").strip().casefold())
    return bool(re.fullmatch(r"(?:मेरा\s+नाम\s+क्या\s+है|what\s+is\s+my\s+name|who\s+am\s+i)", value, re.I))

def latest_valid_user_name_memory(memories: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Select the newest valid user-name memory from owner-scoped records."""
    matches = []
    for index, item in enumerate(memories if isinstance(memories, list) else []):
        if not isinstance(item, dict):
            continue
        match = re.fullmatch(r"User's\s+name\s+is\s+(.+?)", str(item.get("memory") or "").strip(), re.I)
        if match and is_valid_person_name(match.group(1)):
            stamp = item.get("created_at") or item.get("updated_at") or ""
            try:
                order_key = (1, float(stamp), index)
            except (TypeError, ValueError):
                order_key = (0, str(stamp), index)
            matches.append((order_key, item))
    if not matches:
        return None
    matches.sort(key=lambda row: row[0], reverse=True)
    return matches[0][1]

def filter_user_name_memories(memories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep only the latest valid name record; discard stale or invalid name candidates."""
    latest = latest_valid_user_name_memory(memories)
    latest_id = str(latest.get("id") or "") if latest else ""
    filtered = []
    for item in memories if isinstance(memories, list) else []:
        if not isinstance(item, dict):
            continue
        if re.match(r"User's\s+name\s+is\s+", str(item.get("memory") or "").strip(), re.I):
            if latest is None or str(item.get("id") or "") != latest_id:
                continue
        filtered.append(item)
    return filtered

def extract_user_name(message: str) -> str | None:
    """Extract a plainly stated first-person name; never infer a name from questions."""
    value = str(message or "").strip()
    if is_user_name_question(value) or "?" in value or "？" in value:
        return None
    patterns = (
        r"^(?:मेरा\s+नाम)\s+(.+?)(?:\s+है)?[.!।]*$",
        r"^(?:my\s+name\s+is|my\s+name's|i\s+am|i'm)\s+(.+?)[.!]*$",
    )
    match = None
    for pattern in patterns:
        match = re.fullmatch(pattern, value, re.I)
        if match:
            break
    if not match:
        return None
    name = re.sub(r"\s+", " ", match.group(1).strip(" '“”‘’,.!?।"))
    if not (1 < len(name) <= 80) or len(name.split()) > 4 or not is_valid_person_name(name):
        return None
    if re.search(r"[\d@:/]|https?://", name, re.I):
        return None
    if any(not (char.isalpha() or unicodedata.category(char).startswith("M") or char.isspace() or char in ".-'’") for char in name):
        return None
    if name.split()[0].casefold() in {"a", "an", "the", "very"}:
        return None
    return name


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
    force_update: bool = False,
    force_delete: bool = False,
) -> list[dict[str, str]]:
    """Ask the configured free-first model for at most two durable memory candidates."""
    if is_user_name_question(message):
        return []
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
            "Return ONLY valid JSON: {\"memories\":[{\"action\":\"new|update|delete\",\"existing_id\":\"exact existing memory id for update/delete, otherwise empty\",\"memory\":\"...\",\"category\":\"relationship|preference|goal|project|event|context\"}]}. "
            "Return an empty array for casual one-off events, small losses, temporary details, jokes, speculation, "
            "or facts unlikely to help future conversations. Save durable preferences, ongoing projects, long-term goals, "
            "important relationships, and meaningful events. Infer importance from context, not from a save command. "
            "If the latest message adds significance to an earlier event (for example, a lost note later identified by a meaningful serial number), "
            "connect the details and save one concise combined memory. If an existing memory clearly describes the same event/person/project, return action=update and its exact existing_id, rewriting it as one concise complete memory. Never invent missing details. "
            "Treat accusations/opinions about other people as the user's report or perception, never as verified fact; "
            "use wording like 'User reported that...' and avoid permanent absolute labels. "
            "Never save question words or placeholders as a person's name: क्या, कौन, कैसे, कहाँ, कब, क्यों, कितना, kya, kaun, what, who, how, where, when, why, unknown. " 
            "A message asking 'मेरा नाम क्या है' is always a question, even without punctuation, never a save instruction. "
            "Do not output passwords, OTPs, API keys, financial credentials, or sensitive personal data. "
            "Compare with existing memories and return only genuinely new information; do not repeat existing facts. "
            + ("EXPLICIT UPDATE MODE: The user directly asked to update an existing memory. You MUST select the single best matching existing memory and return action=update with its exact id. Rewrite that same memory to preserve its existing facts and incorporate all new durable details from the latest user message. Do not return action=new. If no matching existing record exists, return an empty array; never insert a replacement. "
               if force_update else "")
            + ("EXPLICIT DELETE MODE: The user directly asked to delete one existing memory. Select only the single best matching record from EXISTING MEMORIES and return action=delete with its exact existing_id. Keep the memory field equal to the existing memory text. Never return new or update. If no unique clear match exists, return an empty array. Do not infer a target from unrelated conversation. " if force_delete else "")
            + "Maximum two concise memories, each under 300 characters. No prose or markdown."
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
        proposed_name = re.search(r"User's\\s+name\\s+is\\s+(.+?)\\s*$", memory, re.I)
        if proposed_name and not is_valid_person_name(proposed_name.group(1)):
            continue
        requested_action = str(item.get("action") or "").strip().lower()
        action = requested_action if requested_action in {"new", "update", "delete"} else "new"
        existing_id = str(item.get("existing_id") or "").strip()[:80] if action in {"update", "delete"} else ""
        if action in {"update", "delete"} and not existing_id:
            continue
        if force_update and action != "update":
            continue
        if force_delete and action != "delete":
            continue
        if (force_update or force_delete) and existing_id not in {str(row.get("id") or "") for row in safe_existing}:
            continue
        output.append({"action": action, "existing_id": existing_id, "memory": memory, "category": str(item.get("category") or "context")[:40]})
    return output
