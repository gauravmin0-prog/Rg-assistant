"""Validate Dharmik KB IDs, exact-match keys, JSON syntax and lookup latency."""
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "dharmik_kb.json"
sys.path.insert(0, str(ROOT))
from backend.dharmik_kb import build_index, normalize_kb_text  # noqa: E402


def main():
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    entries = payload.get("entries")
    if not isinstance(entries, list):
        raise SystemExit("FAIL: entries must be a JSON array")
    ids = [item.get("id") for item in entries]
    if len(ids) != len(set(ids)):
        raise SystemExit("FAIL: duplicate IDs")
    key_owner = {}
    for item in entries:
        for key in [item.get("question", ""), *item.get("keywords", [])]:
            normalized = normalize_kb_text(key)
            if not normalized:
                raise SystemExit(f"FAIL: empty normalized key in {item.get('id')}")
            previous = key_owner.get(normalized)
            if previous:
                raise SystemExit(f"FAIL: duplicate normalized keyword {key!r}: {previous} and {item.get('id')}")
            key_owner[normalized] = item.get("id")
    index = build_index(entries)
    samples = [item["question"] for item in entries]
    timings = []
    for sample in samples:
        start = time.perf_counter()
        index.get(normalize_kb_text(sample))
        timings.append((time.perf_counter() - start) * 1000)
    print(f"PASS: valid JSON; {len(entries)} unique IDs; {len(key_owner)} unique exact-match keys")
    print(f"Lookup index: {len(index)} keys; median {statistics.median(timings):.6f} ms, max {max(timings):.6f} ms")
    print("Lookup is in-memory dictionary exact-match (no fuzzy scan).")


if __name__ == "__main__":
    main()
