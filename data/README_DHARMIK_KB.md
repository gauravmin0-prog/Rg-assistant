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
