"""Exact-match, zero-token lookup for the curated dharmik knowledge base."""
import json
import re
import unicodedata
from pathlib import Path

try:
    from .universal_qa import normalize_universal_question
except ImportError:
    from universal_qa import normalize_universal_question

_DATA_PATH = Path(__file__).resolve().parent.parent / "data" / "dharmik_kb.json"


def normalize_kb_text(value: str) -> str:
    """Preserve the validator's stable legacy exact-match key."""
    value = str(value or "").casefold()
    return "".join(
        ch for ch in value
        if ch.isalnum() or unicodedata.category(ch).startswith("M")
    )


def load_entries(path: Path = _DATA_PATH) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise ValueError("Dharmik KB must contain an entries array")
    seen = set()
    for item in entries:
        if not all(isinstance(item.get(k), str) and item[k].strip() for k in ("id", "category", "question", "answer")):
            raise ValueError("Each KB entry needs non-empty id, category, question and answer")
        if item["id"] in seen:
            raise ValueError(f"Duplicate dharmik KB id: {item['id']}")
        seen.add(item["id"])
        if not isinstance(item.get("keywords", []), list):
            raise ValueError(f"keywords must be a list for {item['id']}")
    return entries


def build_index(entries: list[dict]) -> dict[str, dict]:
    index = {}
    for item in entries:
        values = [item["question"], *item.get("keywords", [])]
        for value in values:
            key = normalize_kb_text(value)
            if key and key not in index:
                index[key] = item
    return index


_ENTRIES = load_entries()
_INDEX = build_index(_ENTRIES)


def _build_universal_index(entries: list[dict]) -> dict[str, dict]:
    candidates: dict[str, dict | None] = {}
    for item in entries:
        for value in [item["question"], *item.get("keywords", [])]:
            key = normalize_universal_question(value)
            if not key:
                continue
            if key in candidates and candidates[key] is not None and candidates[key]["id"] != item["id"]:
                candidates[key] = None
            elif key not in candidates:
                candidates[key] = item
    return {key: item for key, item in candidates.items() if item is not None}


_UNIVERSAL_INDEX = _build_universal_index(_ENTRIES)


def lookup_dharmik_answer(message: str) -> dict | None:
    """Exact legacy match first, then unambiguous universal alias match."""
    key = normalize_kb_text(message)
    universal_key = normalize_universal_question(message)
    item = _INDEX.get(key) if key else None
    if item is None and universal_key:
        item = _UNIVERSAL_INDEX.get(universal_key)
    if item is None:
        return None
    return {"id": item["id"], "category": item["category"], "question": item["question"], "answer": item["answer"]}

# KB dataset is maintained at repository-root data/dharmik_kb.json; resolve relative to this module.
