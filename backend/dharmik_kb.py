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
    """Canonical topic aliases plus wrapper cleanup, then compact exact-match key."""
    return "".join(normalize_universal_question(value).split())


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


def lookup_dharmik_answer(message: str) -> dict | None:
    """Only exact normalized full-message matches qualify; no fuzzy/substring matching."""
    key = normalize_kb_text(message)
    if not key:
        return None
    item = _INDEX.get(key)
    if item is None:
        return None
    return {"id": item["id"], "category": item["category"], "question": item["question"], "answer": item["answer"]}

# KB dataset is maintained at repository-root data/dharmik_kb.json; resolve relative to this module.
