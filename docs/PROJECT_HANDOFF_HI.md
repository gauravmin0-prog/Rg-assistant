# RG Assistant — Complete Project Handoff (Hindi)

> Last inspected: 2026-12-19. This document is a code-and-operations handoff, not a claim that every feature is production-ready. It describes the repository branch `feature/rg-persistent-memory` as inspected. Re-check live services before changing anything.

## 1. Project identity

- Project: **RG Assistant 2.0 / RG Premium 2.1**
- Repository: https://github.com/gauravmin0-prog/Rg-assistant
- Default branch: `main`
- Active development branch inspected: `feature/rg-persistent-memory`
- Documentation branch: `docs/rg-project-handoff`
- Open pull request: [PR #2 — Add Cloudflare-backed persistent memory](https://github.com/gauravmin0-prog/Rg-assistant/pull/2)
- Product goal: mobile-first Hindi/Hinglish personal AI assistant, with a gentle feminine RG persona, voice, image generation, skills, Python Lab, and persistent user memory.

## 2. Important safety rules — read first

1. **Do not change production Render services or the `main` branch without Gaurav's explicit approval.**
2. Do not merge PR #2 until staging validation is complete and Gaurav explicitly approves.
3. Keep all API keys, admin tokens, OAuth secrets and credentials out of GitHub, browser JavaScript, logs, screenshots and chat.
4. Use a separate feature/docs branch for work. Prefer minimal, reversible changes.
5. Never report a test, deployment, save, or integration as successful unless the result was actually observed.
6. Never run user-generated code inside the FastAPI web process.
7. The GitHub repository is public. Never commit private user information or environment variable values.
8. Staging auto-deploys from the feature branch. A code commit there may trigger a staging deploy. Documentation-only branch avoids changing that branch.
9. Production is separate from staging. Do not assume a staging URL or config is production.

## 3. Architecture overview

```text
Android / Desktop Browser
        |
        v
Frontend: HTML + CSS + JavaScript (PWA)
        |
        | HTTPS JSON API
        v
FastAPI backend (Python 3.11)
        |
        +--> Groq OpenAI-compatible chat API (primary)
        |
        +--> Gemini OpenAI-compatible chat API (fallback)
        |
        +--> Gemini image generation (when configured)
        |
        +--> Cloudflare Worker /memory
        |         |
        |         v
        |       Cloudflare D1: memories table
        |
        +--> Tavily web search (when configured/needed)
        |
        +--> ElevenLabs speech API (when configured)
        |
        +--> SQLite: chat history + usage (host storage dependent)
```

Frontend and backend are separate Render services. The frontend calls the backend URL set in `frontend/config.js`.

## 4. Languages and technologies

| Layer | Technology | Main files |
|---|---|---|
| Frontend | HTML5 | `frontend/index.html`, dashboards |
| Styling | CSS3 | `frontend/style.css` |
| Browser logic | JavaScript (vanilla) | `frontend/app.js`, `frontend/python-lab.js` |
| Backend | Python 3.11+, FastAPI | `backend/main.py` |
| HTTP client | Python httpx | backend requirements |
| Local database | SQLite | configured by `DATABASE_PATH` |
| AI chat | Groq + Gemini APIs | `backend/ai_router.py` |
| Prompt skills | Python | `backend/rg_skills.py` |
| Workflow plans | Python | `backend/rg_workflows.py` |
| Browser Python runtime | Pyodide 0.27.7 | `frontend/python-lab.js` |
| Persistent memory | Cloudflare Worker + D1 | Worker is deployed separately |
| Hosting | Render | `render.yaml` and Render services |
| CI | GitHub Actions | `.github/workflows/` |
| PWA | Web App Manifest + Service Worker | `frontend/manifest.json`, `frontend/sw.js` |

## 5. Repository map

### Root
- `README.md`: currently only a minimal placeholder.
- `README_HI.md`: Hindi project overview and setup notes.
- `render.yaml`: Render Blueprint for production-named services.
- `.github/workflows/rg-backend-tests.yml`: backend unit tests and JavaScript syntax checks.
- `.github/workflows/rg-coding-engine.yml`: coding-engine policy tests.

### Backend
- `backend/main.py`: FastAPI app, SQLite setup, chat endpoint, history, memory routes, status endpoints, image generation, speech, search and admin overview.
- `backend/ai_router.py`: Groq → Gemini fallback router, timeouts, rate-limit cooldowns and sanitized errors.
- `backend/rg_skills.py`: prompt-guidance skill catalog and skill selection.
- `backend/rg_workflows.py`: deterministic inspect → plan → implement → test → report workflow description.
- `backend/coding_engine.py`: coding-engine safety/policy foundation; not a full autonomous code runner.
- `backend/test_ai_router.py`, `backend/test_rg_skills.py`, `backend/test_rg_workflows.py`: unit tests.
- `backend/tests/test_coding_engine.py`: coding-engine policy tests.
- `backend/requirements.txt`: FastAPI, Uvicorn, httpx, python-dotenv.
- `backend/requirements-dev.txt`: development/test dependencies.
- `backend/.env.example`: local environment variable names/examples; never put real secrets here.

### Frontend
- `frontend/index.html`: main chat page and menu.
- `frontend/style.css`: responsive / visual design.
- `frontend/app.js`: chat, local chat cache, voice input/output, image requests, UI state, session and user IDs.
- `frontend/config.js`: backend API base URL; feature branch currently points to staging.
- `frontend/python-lab.js`: sandboxed browser Python editor and test runner.
- `frontend/admin.html`: owner usage dashboard; requires admin token.
- `frontend/user-dashboard.html`: public provider status view.
- `frontend/manifest.json`: PWA manifest; currently has an empty icons array.
- `frontend/sw.js`: service worker cache; currently cache key is `rg-shell-v22`.

## 6. Main backend API routes

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| GET | `/api/ai-status` | Safe provider status (no keys) |
| GET | `/api/skills` | Public prompt-guidance skill catalog |
| GET | `/api/history?session_id=...` | Recent chat history for a session |
| POST | `/api/chat` | Main RG chat endpoint |
| GET | `/api/memory` | Admin-protected persistent memory list |
| POST | `/api/memory` | Admin-protected persistent memory save |
| DELETE | `/api/memory` | Admin-protected memory deletion |
| GET | `/api/admin/overview` | Owner-only provider and token usage |
| POST | `/api/image` | Image generation |
| POST | `/api/speech` | Speech generation |
| GET | `/api/cloudflare-check` | Cloudflare API token check (only if configured) |

### Chat request identity
The frontend sends `message`, `session_id`, and `user_id` to `POST /api/chat`.
- `session_id` identifies a conversation/session and may change for a new chat.
- `user_id` is intended to remain stable across chats on the same browser.
- Frontend localStorage key for stable identity: `rg_persistent_user_v1`.
- Frontend localStorage key for current session: `rg_current_session_v1`.
- Chat cache key prefix: `rg_chat_`.
- Backend hashes the stable user ID with SHA-256 to derive the Cloudflare memory owner ID.

**Cross-device / other ChatGPT account limitation:** the stable ID is currently browser-local. A different browser, device, cleared storage, or another ChatGPT account does not automatically inherit that localStorage ID or ChatGPT conversation history. To share RG identity safely across devices, a proper sign-in/account system and server-issued user ID are still needed. This GitHub handoff makes project details available to anyone with repository access, but it does not automatically transfer ChatGPT account memory or chat history.

## 7. AI routing

File: `backend/ai_router.py`

- Free-first provider order: Groq first, Gemini second.
- Groq model constant: `qwen/qwen3.8-27b`.
- Gemini model constant: `gemini-3.5-flash-lite`.
- `ALLOW_PAID_API = False`.
- Provider API keys are read from server environment variables only.
- Includes request timeout and cooldown behavior for rate limits, transient failures and auth/request errors.
- Fallback response is returned if no provider is usable.
- Public status must never expose provider credentials.

Image generation is implemented separately in `backend/main.py`; it prefers Gemini image generation when configured and has fallback image services in the code. Verify live provider availability before promising image generation.

## 8. RG personality, skills and workflows

- The system prompt in `backend/main.py` defines RG as a warm, gentle, feminine Hindi/Hinglish assistant.
- `rg_skills.py` contains prompt-guidance packs: Coding & Debugging, Documents & Office Files, Design & Visual Direction, Web App Testing, Planning, Skill Creator.
- These are guidance prompts, not independent external tools. They do not provide GitHub write access or execute external tasks by themselves.
- `rg_workflows.py` describes structured workflows, but a workflow description is not proof that code was edited or tests were run.
- The coding engine is a policy foundation only. It is not yet a fully isolated autonomous coding runner.

## 9. Persistent memory — current design

### Components
- Cloudflare Worker name: `rg-assistant-memory`
- Worker URL: `https://rg-assistant-memory.gauravmin0.workers.dev`
- D1 database: `rg-assistant-memory`
- D1 database ID: `596d3d23-ccee-4f0f-b6c5-01bd4b6421bc`
- D1 binding: `MEMORIES_DB`
- Table: `memories(id, owner_id, memory, category, created_at, updated_at)`
- Worker endpoints: GET, POST, DELETE `/memory`, protected by Bearer API key.
- Backend uses `RG_MEMORY_API_URL` and `RG_MEMORY_API_KEY` to call Worker.
- Backend admin routes use `RG_ADMIN_TOKEN` via `x-rg-admin-token` header.
- Do not place the values of these secrets in this file or GitHub.

### Normal chat memory flow
1. Frontend sends stable browser `user_id` with chat request.
2. Backend hashes `user_id` using SHA-256.
3. Explicit remember request is detected in `/api/chat`.
4. Backend sends the memory text to Worker POST /memory.
5. Worker stores it in D1.
6. Backend loads up to 40 memories for that same owner ID and appends them as a system context block.
7. API response includes `memory_saved` so the UI/model can be honest.

### Important implementation note
The explicit remember regex currently recognizes several Hindi and English endings. The specific phrase `save kar lo` / `isko permanent memory me save kar lo` was found not to match at the last code inspection. Do not assume all Hinglish phrasings are supported; add extraction tests and extend matching carefully.

### Admin-route identity caveat
The admin `/api/memory` endpoints currently accept a parameter named `session_id` and hash it, while normal chat memory uses `user_id`. Review this before building a memory management UI; ensure admin operations use the same canonical owner identity as chat.

### Last verified D1 state (2026-12-18)
A read-only D1 check returned three rows:
- `मेरा नाम गौरव है` (category `user`)
- `मेरे दोस्त का नाम मनीष है` (category `user`)
- `RG isolation test secret A` (category `test`, separate owner ID)
The Manish memory was confirmed stored in D1. This proves insertion, not yet a completed fresh-chat recall test on another device/browser.

## 10. Frontend identity, voice and Python Lab

### Chat and identity
- Vanilla JavaScript in `frontend/app.js`.
- Chat history is cached in browser localStorage and fetched from backend `/api/history`.
- Stable user identity is stored in localStorage under `rg_persistent_user_v1`.
- New session changes session ID but should preserve user ID on the same browser.
- The feature branch `frontend/config.js` points to staging API URL. Do not copy this into production.

### Voice
- Frontend includes browser speech recognition / speech synthesis support in `app.js`.
- Backend `POST /api/speech` uses ElevenLabs if the server environment is configured.
- Environment variable names include `ELEVENLABS_API_KEY` and `ELEVENLABS_VOICE_ID`.
- Voice features depend on browser/device support and server-side configuration; verify live before claiming available.

### Python Lab
- Pyodide 0.27.7 runs inside an isolated iframe.
- Source cap: 20,000 characters.
- Run timeout: 90 seconds.
- Standard library only by default; package installation is not enabled.
- No local file access and no network access in the sandbox; CDN access is needed to load Pyodide on first use.
- Supports code run, unittest run, and sending code/output to RG for debugging.
- This is browser-side execution, not a server shell and not autonomous repo editing.

## 11. Render deployment map

Known services from project operations (re-check before acting):
- Production backend: `rg-assistant-api`, service ID `srv-dch8022vcj2c73a81h1g`, branch `main`.
- Staging backend: `rg-assistant-api-staging`, service ID `srv-dcikv16gekts73fd8nrg`, branch `feature/rg-persistent-memory`, root directory `backend`.
- Staging backend URL: https://rg-assistant-api-staging.onrender.com
- Staging frontend: `rg-assistant-web-staging`, service ID `srv-dcilummk1f9s73cf4f7g`, branch `feature/rg-persistent-memory`, root directory `frontend`.
- Staging frontend URL: https://rg-assistant-web-staging.onrender.com
- Production API URL: https://rg-assistant-api.onrender.com
- Render workspace ID: `tea-dch7uess728c73c720n0`.

`render.yaml` currently describes production-named services and should not be treated as a complete description of manually created staging services. The repo's Render Blueprint sets Python 3.11.11, backend rootDir, Uvicorn start command, health check, SQLite path and environment variable names.

**Storage warning:** `DATABASE_PATH=/tmp/rg_memory.db` on an ephemeral Render filesystem is not durable across restarts/redeploys. Cloudflare D1 is the persistent store for explicit memories; SQLite chat history and usage may be lost unless backed by a persistent disk or external database.

## 12. CI and tests

### Workflow: `rg-backend-tests.yml`
- Python 3.11
- Installs `backend/requirements.txt`
- Runs:
  `python -m unittest backend.test_ai_router backend.test_rg_skills backend.test_rg_workflows`
- Node.js 20
- Runs `node --check frontend/app.js && node --check frontend/python-lab.js`

### Workflow: `rg-coding-engine.yml`
- Python 3.11
- Installs dev requirements
- Runs `python -m compileall -q .`
- Runs `python -m pytest -q tests/test_coding_engine.py`

CI definitions exist in the branch. This document does not assert that the latest run passed; check the Actions tab for the exact current commit and status.

## 13. Current deployment / PR safety state

- PR #2 is open at the time it was inspected. It is titled “Add Cloudflare-backed persistent memory for RG”.
- PR description says staging validation is required for memory save, read, delete and chat recall before merge.
- Keep PR unmerged until the owner explicitly approves after staging checks.
- Last known feature branch commit when inspected: `caa62538bfc5ba5cfc6c40ce54d09fc8f7957570`.
- The docs branch is intentionally separate and should not auto-deploy to Render.

## 14. Environment variable checklist (names only; values must remain secret)

Backend variables seen in code/config:
- `PYTHON_VERSION`
- `DATABASE_PATH`
- `LLM_API_KEY`
- `LLM_BASE_URL`
- `LLM_MODEL`
- `GEMINI_API_KEY`
- `RG_MEMORY_API_URL`
- `RG_MEMORY_API_KEY`
- `RG_ADMIN_TOKEN`
- `TAVILY_API_KEY`
- `ELEVENLABS_API_KEY`
- `ELEVENLABS_VOICE_ID`
- Optional image-generation model variables used by the backend.

Never paste secret values into GitHub, screenshots or chat. Set them only in the relevant hosting provider's secret/environment settings.

## 15. Known gaps / next work — prioritized

### P0 — before merging memory work
1. Test Manish memory recall in a new chat on the same browser.
2. Test memory read and delete using the correct canonical user identity.
3. Fix admin memory route identity mismatch (`session_id` vs `user_id`) with tests.
4. Add Hinglish extraction support for `isko permanent/parmanent memory me save kar lo` and `save kar lo`.
5. Check staging logs and CI results. Keep production untouched until approval.

### P1 — account and cross-device continuity
1. Add a secure sign-in/account identity system; browser localStorage ID is not a cross-device identity.
2. Migrate to server-issued user IDs and authenticated ownership.
3. Add safe export/import of user memory, with explicit user consent.
4. Decide whether chat history should be persistent in a managed database rather than ephemeral SQLite.
5. Add backup and restore procedures.

### P1 — security and operations
1. Replace wildcard CORS with explicit allowed frontend origins.
2. Add user authentication, authorization, rate limiting and abuse controls.
3. Review memory endpoints and owner isolation; do not rely on an unguessable browser ID as authentication.
4. Add structured but redacted logs and health checks for all external providers.
5. Review public endpoints such as `/api/cloudflare-check` before public release.
6. Add dependency pinning, security scanning and a documented rollback procedure.

### P2 — Android / Play Store
1. Current product is a PWA; the manifest currently has no icons.
2. For Play Store distribution, create a proper Android package (for example a TWA or native wrapper), app icons, signing key, privacy policy, store listing and Play Console release.
3. Test install, offline shell, login, permissions, speech and network behavior on real Android devices.
4. Do not call the PWA a Play Store APK until an Android package is built and signed.

### P2 — product polish
- Add file upload/download and document storage integration.
- Add a user-facing memory manager with view/edit/delete/export.
- Add automated end-to-end tests for chat, voice, image and memory flows.
- Add observability and quotas for free provider usage.

## 16. How to resume work from another ChatGPT account

1. Open this public repository: https://github.com/gauravmin0-prog/Rg-assistant
2. Open this handoff document on branch `docs/rg-project-handoff`.
3. Give the new assistant this instruction:

   “We are continuing RG Assistant. First read `docs/PROJECT_HANDOFF_HI.md` and inspect the current GitHub repository and deployment state. Do not assume the handoff is still current. Do not change production or merge any PR without my explicit approval. Tell me the last verified state and the single safest next step. Explain in simple Hindi, one step at a time.”

4. Also share the active branch, current staging URLs and any new changes since this document was written.
5. If the repository becomes private, connect GitHub access for the new ChatGPT account or provide the handoff document directly.

**Important:** a different ChatGPT account does not automatically receive this account's chat history, memory or connected-app permissions. This handoff file is the portable project record. Keep it updated after significant changes.

## 17. Last known next step

Do not start a new feature immediately. First perform a read-only status check of:
- current branch and PR #2 status,
- latest CI checks,
- staging frontend and backend deploy status,
- D1 memory recall in a new chat.

Then report the evidence and ask Gaurav before any production or merge action.

## 18. Approved change-record workflow

- Whenever the owner approves a change to RG, edit the relevant source/config/test/documentation file in the GitHub repository; do not leave an approved project change only in chat.
- Update or add tests when the change affects behavior. Run the relevant checks and record the actual result; never mark an unrun test as passed.
- Keep code changes on the appropriate development/staging branch and keep production `main` untouched unless the owner explicitly approves a production change.
- Do not merge a PR or deploy to production without explicit approval.
- For significant changes, update this handoff document with the changed files, commit/branch, verification performed, and any remaining caveats.
- After a change, provide the owner a direct GitHub link to the changed file (and, when useful, a commit/PR link) so it can be opened, shared, or copied.
- This public repository must contain code and non-sensitive project documentation only. Never add API keys, tokens, passwords, private personal records, or other secrets.


## 19. Quick resume phrase for a new ChatGPT chat

If the current ChatGPT conversation reaches its maximum length, start a new chat and paste this exact message:

> **RG PROJECT RESUME —** Hum RG Assistant project continue kar rahe hain. Sabse pehle is permanent GitHub handoff file ko poora padho: https://github.com/gauravmin0-prog/Rg-assistant/blob/docs/rg-project-handoff/docs/PROJECT_HANDOFF_HI.md . Is file ko project ka main handoff record mano. Phir GitHub repository ki current state, branches, open PR, latest commits aur staging status verify karo. Pichhli chat ki details mujhse dobara mat puchho jab tak file aur repo check na kar lo. Mujhe Hindi/Hinglish mein ek-ek step samjhao. Approved changes ko relevant project files mein commit karo, tests ka asli result batao, aur production mein bina meri clear permission kuch deploy/merge mat karna. Pehle batao hum kahan ruke the aur agla safest step kya hai.

If GitHub access is not connected in the new ChatGPT account, connect the GitHub app/connector with access to this repository. The public handoff link can be opened without that connection, but editing the repository requires authenticated GitHub write permission.

## 20. ChatGPT conversation-length warning is not a GitHub problem

The Android screenshot shared on 2026-12-19 shows ChatGPT's notice: “You've reached the maximum length for this conversation… start a new chat.” This is a limit of that ChatGPT conversation thread, not a GitHub repository/file error. It does not by itself delete, corrupt, or block the GitHub repository, commits, branches, or the handoff document. Start a new ChatGPT chat and use the exact resume phrase in section 19. The new chat can continue from the GitHub handoff after it has access to the public file and, for edits, the user's GitHub connection. The screenshot also shows an “Unable to send” message because the conversation hit its limit; do not interpret that as a GitHub failure.

## 21. Approved product requirement: context-aware automatic memory

The owner described the desired behavior with these examples. Treat this as an approved product requirement for the RG automatic-memory feature; it is a specification, not proof that the feature has been implemented.

### Desired behavior
- RG should infer whether a detail is likely to be useful in future conversations without requiring the user to say “remember this” or “save this”.
- Do not save ordinary, one-off, low-value events by default (example: “I went out and lost ₹10”).
- Save durable, useful relationship/context information when clearly relevant (example: user describes Manish as a close friend).
- Store interpersonal allegations and opinions as attributed user reports, not verified facts (example: “User reported that Sumit took money and described him negatively”). Avoid turning a single incident into a permanent absolute label about a person.
- Later details can change the importance of an earlier event. Example: if the user later says the lost ₹10 note was special because its serial number was 786, RG should connect this to the earlier lost-note event and may then save the event as meaningful context.
- Merge or update related memories rather than creating duplicates; retain uncertainty and provenance where useful.
- If the reference to an earlier event/person is ambiguous, ask a short clarification instead of attaching the memory to the wrong entity.

### Memory selection and privacy guardrails
- Prefer stable preferences, ongoing projects, long-term goals, important relationships as described by the user, and context likely to improve future assistance.
- Do not save routine transient chatter, passwords, OTPs, API keys, access tokens, payment credentials, or other secrets.
- Do not automatically save sensitive personal data. Ask for explicit permission where required; respect requests not to remember and requests to correct/delete.
- Keep memories concise, factual, attributed, and scoped to the correct user owner ID.
- Apply deduplication, relevance scoring, confidence thresholds, and recency/decay where appropriate. A low-confidence inference should not silently become a permanent fact.
- Tell the user when a meaningful memory was saved or updated, and be honest if storage failed. Provide a way to review, correct, or delete memories.

### Implementation status
This section records the product behavior requested by the owner. Backend automatic extraction, entity/event linking, safety filtering, deduplication, update logic, and tests still need to be implemented and validated on staging. Do not describe this feature as live until those checks pass. Keep production unchanged until explicit approval.

## 22. Automatic Smart Memory implementation work (2026-12-19)

A first implementation pass has been committed on the isolated branch `feature/rg-smart-auto-memory` (not merged and not deployed to production).

Files changed on that branch:
- `backend/rg_memory.py`: model-assisted memory candidate extraction, recent-context support, sensitive-data filters, and near-duplicate detection.
- `backend/main.py`: chat endpoint calls the extractor, includes up to eight recent messages from the same session so a later detail can add significance to an earlier event, stores up to two approved candidates in D1, and reports saved memories in the reply/API response. Explicit save requests keep their existing path.
- `backend/test_rg_memory.py`: tests for secrets/sensitive-topic filtering, duplicates, casual chat, and attributed user reports.
- `.github/workflows/rg-backend-tests.yml`: includes the new memory tests in CI.

Design notes and limitations:
- Automatic extraction currently makes an additional free-first AI-router request per eligible chat turn. This increases latency and consumes provider quota; it does not introduce a paid provider.
- The extractor can only link an earlier casual event when that event is present in the same session's recent chat history (last eight stored messages). It cannot infer context from messages that were never stored or are outside that window.
- Duplicate detection currently uses normalized text similarity, not semantic database upsert. More robust update/merge of existing D1 rows requires confirming/updating the Cloudflare Worker API contract.
- Automatic extraction is best-effort: if the model, Worker, or storage is unavailable, chat should continue without claiming that memory was saved.
- This is an initial implementation and must pass CI plus staging scenario tests (₹10 lost casually → no save; Manish close friend → save; Sumit incident → attributed report; later 786 serial detail → link/update event) before it is considered ready.
- Latest observed CI state at documentation update: run #93 was queued. Do not report tests as passed until a completed successful run is verified.

Next validation steps:
1. Verify GitHub Actions run #93 result and fix any failures.
2. Review the exact Cloudflare Worker POST behavior and add safe update/dedup semantics if supported.
3. Deploy only to an isolated staging service after approval and run the four user scenarios above.
4. Do not merge into `feature/rg-persistent-memory` or deploy production until the owner explicitly approves.

### Verification update (2026-12-19)
- The first CI run (#93) failed because the Hindi sensitive-topic regex used English word-boundary handling around Devanagari text. This was corrected by separating English word-boundary matches from Hindi alternatives.
- Follow-up GitHub Actions run #94 (`RG Backend Tests`) completed successfully, including all backend unit tests and frontend JavaScript syntax checks.
- GitHub Actions run #42 (`RG Coding Engine Policy Tests`) completed successfully.
- Draft PR #3 is open: https://github.com/gauravmin0-prog/Rg-assistant/pull/3 . Base is `feature/rg-persistent-memory`; it is not merged. No staging or production deployment has been performed from this new branch.
- CI passing does not replace live staging validation. The four memory scenarios and Cloudflare Worker duplicate/update behavior still need staging tests before merge.

## 23. Worker deduplication and memory enrichment update (2026-12-19)

Additional source changes have been added to the same draft PR #3 on `feature/rg-smart-auto-memory`:
- `cloudflare/worker.js` is now version-controlled in GitHub (the previously deployed Worker source was not in the repository).
- Worker POST checks for an exact same-owner duplicate before inserting; an exact duplicate reuses its existing ID and refreshes category/updated_at instead of creating another row.
- Worker PUT supports owner-scoped update by memory ID; cross-user IDs cannot update another user's memory.
- Backend extractor now sees existing memory IDs and may propose an explicit `action=update` with an existing ID when later context enriches an earlier event. Backend validates that ID belongs to the current user's loaded memories before issuing PUT. New entries still go through near-duplicate checks.
- Added a unit test for the contextual update case.

Important deployment boundary:
- These Worker changes are source-only at this stage. The live Worker and production D1 have NOT been changed. Do not deploy this Worker code directly to production until a separate staging Worker + staging D1 are provisioned and tested.
- The Worker endpoint's POST duplicate guard checks exact case-insensitive trimmed text. Near-duplicate detection remains in the backend; simultaneous identical requests could still race because the production table currently has no unique expression index.
- Before production rollout, validate POST exact duplicate, PUT same-owner update, PUT wrong-owner rejection, DELETE owner isolation, and backend scenario tests against staging resources.
