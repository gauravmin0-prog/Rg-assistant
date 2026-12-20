# Dharmik Knowledge Base import format

File: `data/dharmik_kb.json`

Top-level shape:
```json
{
  "version": 1,
  "language": ["hi", "hinglish", "en"],
  "entries": [
    {
      "id": "dh-001",
      "category": "gita",
      "question": "भगवद्गीता में कितने अध्याय हैं?",
      "keywords": ["गीता अध्याय", "bhagavad gita chapters"],
      "answer": "भगवद्गीता में 18 अध्याय हैं।"
    }
  ]
}
```

## Import rules

- Each `id` must be unique; use stable IDs such as `dh-001`.
- `category`, `question`, and `answer` are required non-empty strings.
- `keywords` is a list of exact alternate phrasings, Hindi/Hinglish/English spellings, and aliases.
- Add only fact-checked, concise answers. Record a source/reference in the answer or in a future optional `source` field when curating contested or edition-dependent details.
- Lookup uses case-folding and removes spaces/punctuation, but preserves Hindi combining marks. It matches the complete normalized user message to a question or keyword. There is no fuzzy, substring, embedding, or partial matching.
- Complex questions must remain unmatched and go through normal Gemini/Groq routing.
- After bulk import, run `python -m unittest backend.test_dharmik_kb` and the full backend workflow. Do not import unreviewed scraped content directly.
- The KB is loaded once at backend startup. A new deployment is needed after changing the JSON file.

## Batch 1 — 2026-12-20

- Added 147 additional concise Q&A records (dh-074 through dh-220); total **220** entries.
- Every new record has one Hindi question plus separate Hinglish and English exact-match aliases.
- Coverage: Gita, Ramayana, Mahabharata, Vedas, Upanishads, Puranas, deities, Jyotirlingas, pilgrimage, festivals, vrat and common devotional concepts.
- Wording distinguishes textual facts from popular/region-specific traditions. The Lakshman Rekha answer explicitly notes its later-tradition status; Jyotirlinga location answers follow a commonly used list while acknowledging variant identifications.
- Reference material used for curation:
  - Government of India's Vedic Heritage Portal — Upanishads and Vedic affiliations: https://vedicheritage.gov.in/Upanishads/
  - Shri Kashi Vishwanath official portal — traditional twelve Jyotirlinga list: https://www.shrikashivishwanath.org/mythology/jyotirlings
  - Maharashtra Government Simhastha portal — Jyotirlinga list and location variants: https://simhasthamahakumbh.maharashtra.gov.in/trimbakeshwar-jyotirlinga
  - Clay Sanskrit Library — Valmiki Ramayana seven-kanda structure: https://claysanskritlibrary.org/book-extras/ramayana-book-i-boyhood-ancilliaries-introduction/
  - Drik Panchang — commonly observed vrat categories: https://www.drikpanchang.com/vrats/hindu-vrat-list.html
- Run: python backend/validate_dharmik_kb.py. It checks JSON parsing, unique IDs, unique normalized question/keyword keys, and in-memory exact-lookup timing.
- CI now runs this validator and triggers on data/** changes.
- SQLite migration guidance: keep JSON while the dataset remains read-only and loaded once into a Python dictionary. Reassess around 10,000–25,000 entries or sooner if startup/RSS measurements become material, or if incremental edits, admin CRUD, filtering, source metadata or concurrent curation are introduced. SQLite FTS is not a replacement for exact matching; retain a unique normalized-key table/index and use FTS only as an optional discovery layer.
## Batch 2 — 2026-12-20

- Expanded the KB from 220 to **400 entries** (+180 new records; IDs `dh-221` through `dh-400`).
- New records carry a Hindi question plus Hinglish and English aliases and a concise answer.
- Added coverage for Gita chapter titles and concepts, Ramayana Kandas and characters, Mahabharata relationships, Vedangas, selected Upanishad-Veda affiliations, Puranas, deity attributes, Jyotirlinga and pilgrimage locations, festivals, vrat and common Hindu concepts.
- Answers use cautious qualifiers for traditions that vary (for example, Baidyanath/Nageshwar identifications, Hanuman's parentage, regional festival dates and avatar lists).
- Batch 2 is on `feature/rg-smart-auto-memory`; GitHub Actions run #403 (`50614111270`) is currently validating unit tests, duplicate-key/JSON/lookup checks and Staging E2E. Do not mark PASS until all jobs complete.