# RG Assistant — Complete Project Handoff (Hindi)

> Last inspected: 2026-12-20. This is the master project handoff and consolidated roadmap, not a claim that every feature is production-ready. Current development is on `feature/rg-smart-auto-memory`, built on the persistent-memory work. Re-check live services and commit SHAs before changing anything.

## 1. Project identity

- Project: **RG Assistant 2.0 / RG Premium 2.1**
- Repository: https://github.com/gauravmin0-prog/Rg-assistant
- Default branch: `main`
- Active development branch: `feature/rg-smart-auto-memory`
- Documentation branch / master handoff: `docs/rg-project-handoff`
- Open pull requests: [PR #2 — Add Cloudflare-backed persistent memory](https://github.com/gauravmin0-prog/Rg-assistant/pull/2) and [PR #3 — Add context-aware automatic smart memory](https://github.com/gauravmin0-prog/Rg-assistant/pull/3)
- PR #2 and PR #3 were both observed open and in Draft state on 2026-12-20; PR #3 targets PR #2's feature branch, not `main`.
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
The explicit remember regex currently recognizes several Hindi and English endings. The earlier `save kar lo` / `isko permanent memory me save kar lo` recognition gap was addressed on the smart-memory development branch. The screenshot-backed update reports new Hinglish recognition and GitHub tests passing. The backend also added a post-save D1 read-back check requiring the same ID and memory text before reporting success. This is a code/CI status, not yet proof of a complete live end-to-end test in RG; perform the staging save/read/delete/recall checks listed in the current roadmap before merge.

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
- Staging backend: `rg-assistant-api-staging`, service ID `srv-dcikv16gekts73fd8nrg`, currently configured to branch `feature/rg-smart-auto-memory`, root directory `backend`.
- Staging backend URL: https://rg-assistant-api-staging.onrender.com
- Staging frontend: `rg-assistant-web-staging`, service ID `srv-dcilummk1f9s73cf4f7g`, currently configured to branch `feature/rg-smart-auto-memory`, root directory `frontend`.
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

CI definitions exist in the branch. On 2026-12-20, the owner-provided screenshots and repository status review reported both GitHub Actions workflows passing for the smart-memory development work. Before relying on this for a later commit, re-check the exact commit's Actions runs. A passing CI suite is not a substitute for live staging tests.

## 13. Current deployment / PR safety state

- PR #2 is open and Draft: “Add Cloudflare-backed persistent memory for RG”; head `feature/rg-persistent-memory`, head SHA `caa62538bfc5ba5cfc6c40ce54d09fc8f7957570`, base `main`.
- PR #3 is open and Draft: “Add context-aware automatic smart memory”; head `feature/rg-smart-auto-memory`, head SHA `6db04dab5c3fb59a0fce9a8f45cb1080fc6c068d`, base `feature/rg-persistent-memory`.
- The repository default `main` was observed at `107d2e810e209a05f5a3d6ed4777d02aede40280` (2026-12-18); neither PR had been merged at the time of review.
- Keep both PRs unmerged until staging validation is complete and Gaurav explicitly approves.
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
1. Run a real staging test for Hinglish explicit save phrases including `save kar lo`, `isko permanent memory me save kar lo`, and spelling variants.
2. Confirm the save response is only successful after the Worker/D1 read-back returns the same memory ID and exact text for the same owner.
3. Test memory recall in a fresh chat on the same browser; verify the saved memory is injected for the same stable user ID.
4. Test memory list/read and delete with the canonical owner identity; confirm deletion cannot affect another user's records.
5. Resolve and test the admin memory identity mismatch (`session_id` vs `user_id`) before building a memory manager.
6. Inspect staging logs for errors without exposing secrets; verify backend health and frontend-to-backend connectivity.
7. Re-check GitHub Actions on the exact current head commit. Keep PR #2 and PR #3 unmerged until Gaurav approves.
8. Confirm no production service, `main` branch, production database, or production secrets were changed.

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

Do not start a new feature immediately. First perform the P0 staging validation in section 15, beginning with the backend health check and a controlled Hinglish memory save/read-back test. Do not repeat the test until the latest deployment is confirmed Live. Then test fresh-chat recall, read/list, and delete. Report actual evidence and ask Gaurav before any merge or production action.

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


## 21. Current verified project snapshot — 2026-12-20

This section supersedes older operational notes where they conflict. It records only what was observed or reported in the owner-provided screenshots and the live repository/Render checks performed on 2026-12-20.

### Development and GitHub
- Current smart-memory PR head: `6db04dab5c3fb59a0fce9a8f45cb1080fc6c068d` on `feature/rg-smart-auto-memory`.
- PR #2: open, Draft, not merged; branch `feature/rg-persistent-memory`; base `main`.
- PR #3: open, Draft, not merged; branch `feature/rg-smart-auto-memory`; base `feature/rg-persistent-memory`.
- Default `main` head observed: `107d2e810e209a05f5a3d6ed4777d02aede40280`.
- Owner-provided screenshots show the Hinglish save recognition and D1 read-back verification changes, and report both GitHub Actions tests passing. The repository review also found both CI workflows successful for the smart-memory work. Re-check exact commit status before future release decisions.

### Staging services and latest observed deployments
- Render frontend service `rg-assistant-web-staging` is configured on `feature/rg-smart-auto-memory`; service is not suspended. Its latest observed deployment was Live at commit `3a6593dce22d1212dc3b8446f8236f69b7823649` (2026-12-19).
- Render backend service `rg-assistant-api-staging` is configured on `feature/rg-smart-auto-memory`; service is not suspended. Its latest observed deployment was Live at commit `1d109b773594c70ee6502e3fca5aff5ee668673e` (2026-12-20).
- The PR #3 head SHA `6db04da...` differs from the latest observed backend deployed SHA `1d109b7...`; therefore do not assume the full latest PR head is already deployed. Re-check deployment history and health endpoint before testing.
- Staging URLs: frontend https://rg-assistant-web-staging.onrender.com ; backend https://rg-assistant-api-staging.onrender.com.
- No production deployment, merge, or main-branch change was performed as part of this review/update.

### Smart-memory changes reported in the latest work
- Add recognition for Hinglish save instructions that were previously not reliably treated as explicit persistent-memory commands.
- Separate factual content from the instruction phrase before saving.
- Add a post-save verification: backend reads the record back from D1 and only reports successful save when the same ID and exact text are returned.
- Add tests for this behavior.
- These are implementation/CI claims; staging end-to-end save, recall, list and delete still require direct verification.

## 22. Consolidated RG backlog — master checklist

The following is the authoritative outstanding-work list. Mark an item complete only after implementation and actual verification. Do not delete unfinished items; move completed work to the completed changelog with commit and test evidence.

### P0 — Persistent memory release blockers
- [ ] Confirm the exact latest smart-memory commit is deployed to both staging services; reconcile PR head SHA with Render deployment SHAs.
- [ ] Check backend `/api/health` and frontend-to-backend connectivity on staging.
- [ ] Test Hinglish save phrases: `save kar lo`, `isko permanent memory me save kar lo`, and common spelling variants.
- [ ] Confirm the factual memory text is stored without the instruction words.
- [ ] Confirm backend D1 read-back returns the same record ID and exact text before success is shown.
- [ ] Start a fresh chat in the same browser and verify the saved memory is recalled for the same stable user ID.
- [ ] Verify memory list/read uses the same canonical owner identity as normal chat memory.
- [ ] Verify delete removes only the selected user's intended memory and does not affect another owner; test owner isolation.
- [ ] Fix and test the admin-route `session_id` versus `user_id` identity mismatch.
- [ ] Review staging logs and errors with all tokens, keys and private memory content redacted.
- [ ] Re-run both GitHub Actions workflows on the exact candidate commit.
- [ ] Complete staging evidence review, then ask Gaurav before merging either PR. Do not merge automatically.

### P1 — Identity, accounts and continuity
- [ ] Design secure sign-in/account identity; current stable ID is browser-local localStorage and is not cross-device authentication.
- [ ] Introduce server-issued authenticated user IDs and enforce authorization on every memory operation.
- [ ] Define safe memory export/import with explicit consent and ownership validation.
- [ ] Decide on durable chat-history storage; current SQLite at `/tmp/rg_memory.db` may be lost on ephemeral Render restarts/redeploys.
- [ ] Define backup, restore, retention and user-requested deletion procedures.
- [ ] Decide whether and how account identity can be linked across Android, desktop and browsers.

### P1 — Security, reliability and operations
- [ ] Replace wildcard CORS with explicit allowed origins.
- [ ] Add authentication/authorization, rate limits, abuse controls and per-user quotas.
- [ ] Review memory endpoints and owner isolation; do not treat a browser-generated ID as authentication.
- [ ] Review public `/api/cloudflare-check` behavior and restrict sensitive diagnostics.
- [ ] Add structured redacted logs, provider health checks, alerting and safe error reporting.
- [ ] Pin dependencies and add dependency/security scanning.
- [ ] Document rollback steps for frontend, backend, Worker and D1 schema changes.
- [ ] Verify secret rotation and ensure no secrets or private user data enter this public repository.

### P1 — AI quality and provider operations
- [ ] Verify Groq primary and Gemini fallback behavior with real staging configuration, without exposing keys.
- [ ] Verify rate-limit cooldowns, timeouts and safe fallback messages.
- [ ] Confirm the paid API prohibition remains enforced unless Gaurav explicitly changes the policy.
- [ ] Verify image generation, speech/ElevenLabs and Tavily search independently; do not claim availability until tested.
- [ ] Add provider usage limits, observability and free-tier quota handling.

### P2 — Android, PWA and voice
- [ ] Add valid PWA icons; manifest currently has an empty icons array.
- [ ] Review service-worker cache versioning and offline update behavior.
- [ ] Test installability, offline shell, permissions, speech and network recovery on real Android devices.
- [ ] Decide on TWA/native wrapper, signing, privacy policy, store listing and Play Console release before calling it a Play Store app/APK.
- [ ] Test voice input/output and ElevenLabs configuration across supported devices/browsers.

### P2 — Product features and user experience
- [ ] Build a user-facing memory manager (view, edit, delete, export) only after identity and authorization are fixed.
- [ ] Add safe file upload/download and document storage workflows.
- [ ] Add automated end-to-end tests for chat, voice, image generation, memory and connection recovery.
- [ ] Continue UI/accessibility/mobile polish and test on low-end Android devices.
- [ ] Document feature flags and staged rollout/rollback for user-facing features.

### P2 — Coding Engine and developer tools
- [ ] Continue from the Coding Engine policy foundation; it is not yet a full autonomous code runner.
- [ ] Design an isolated execution environment outside the FastAPI web process; never execute user code inside the web server.
- [ ] Define workspace isolation, filesystem/network restrictions, resource limits, timeout, audit log and approval gates.
- [ ] Add backup-first patch workflow, diff review, tests and explicit approval before repository writes.
- [ ] Add GitHub integration for branch/PR workflows with least privilege; no automatic merge or production deployment.
- [ ] Test Python Lab iframe isolation and document its browser-side limitations.

### Project governance — always required
- [ ] Keep production `main` and production Render services untouched unless Gaurav explicitly approves a specific action.
- [ ] Keep code work on a development/staging branch; use the docs branch for handoff-only updates to avoid staging auto-deploy.
- [ ] Every approved behavior change must update relevant source/config/test/docs files, run the appropriate tests, and record actual results.
- [ ] For each significant change, record date, branch, commit SHA, PR, changed files, tests, deployment SHA and remaining caveats here.
- [ ] Never mark an unrun test, unverified deployment or unconfirmed D1 write as successful.

## 23. Change log — handoff maintenance

- 2026-12-20: Updated the master handoff to reflect the Hinglish explicit-save recognition work, D1 post-save read-back verification, reported passing GitHub tests, PR #2/#3 status, current smart-memory branch, current staging service branch configuration and latest observed Render deployment SHAs. Added a consolidated P0/P1/P2 backlog. This documentation update does not modify application code, merge a PR, or deploy production.


### 2026-12-20 — Persistent-memory verification follow-up (in progress)
- Read-only D1 query against `rg-assistant-memory` found no row containing `RG-2026` in the queried memory table. This is a direct result for the selected D1 database; it does not by itself prove whether another owner/database was used earlier.
- Root cause found in `backend/main.py`: the explicit-save phrase parser did not recognize the exact user wording `RG-2026 ko meri Persistent Memory mein permanently remember karo`. The chat prompt also lacked a grounded, explicit distinction between a successful empty D1 read and a failed/unconfigured read.
- Fix commits pushed to the staging branch `feature/rg-smart-auto-memory`: `e227b13c2bda460aaf9464ccfefa6ae2da2819db` (phrase parser and regex correction), `ea670a5ab37c9005c2af32efc5969a0db55b57d3` (regression tests), and `4191d688112b5e1b3177a64b32920554f2069c53` (ground chat replies in D1 read status).
- Added regression coverage for permanent Hinglish remember phrasing. GitHub Actions and Render staging auto-deploy are still running/pending at the time of this note; do not mark the fix live or tests passed until exact candidate SHA checks finish.
- No D1 rows were inserted/updated/deleted during diagnosis. No PR was merged and no production service or production branch was changed.
- Remaining: confirm CI on the exact latest branch head, confirm Render staging is Live on `4191d688...`, check staging health/logs, then ask the user to run the supplied save + fresh-chat recall test in RG. Verify D1 owner-scoped row read-back before declaring persistence fixed.

- Follow-up correction: the parser now also recognizes the Romanized Hindi connector `mein` and strips instruction fillers such as `ise`/ `isko` from the factual memory text. Latest source commit: `a6a876f276f87fe6bd3b5a0fecc36639644a093e`. Exact-head CI and Render deployment are pending; regression cases include the user's exact `...mein permanently remember karo` phrasing.


### 2026-12-20 — D1 write/read-back hardening (code committed; deployment verification pending)
- Updated `cloudflare/worker.js` on `feature/rg-smart-auto-memory` in commit `005b08520acc5c923b09f9677f52eaeb04ea5a15`.
- New memory insert now requires an explicit successful D1 run result and exactly one changed row, then selects the inserted owner-scoped ID and verifies the stored memory/category before returning `ok:true`.
- Duplicate-save response now reads the existing owner-scoped row back and verifies its exact memory text before returning success.
- Memory update now requires a successful D1 result with exactly one changed row and verifies the updated owner-scoped record by ID/text/category before returning success.
- Delete already had an owner-scoped post-delete SELECT check; it now also requires an explicit successful D1 run result and exactly one changed row before verification.
- These checks are fail-closed: uncertain writes return an error, never a success claim. The FastAPI layer continues its own owner-scoped read-back check after save.
- Pending: Worker deployment/health verification, exact-head GitHub CI, Render staging backend verification, and an end-to-end save/update/delete/recall test. No PR merge or production deployment was performed.


### 2026-12-20 — Cloudflare Staging Worker deployed (version 10)
- Deployed the exact version-controlled `cloudflare/worker.js` from `feature/rg-smart-auto-memory` to **only** `rg-assistant-memory-staging` using the content-only replacement endpoint. This preserved the existing Worker configuration and bindings.
- Cloudflare confirmed deployment version `9d1e5834-f457-4064-8580-9c1a65ae363a` (version number 10), deployment `10b6f41f-f687-4055-a8c7-6ea65cd7a3ba`, at 100%.
- Read-back of Worker settings confirmed the existing `MEMORIES_DB` binding still points to staging D1 `b4485291-89ec-46ab-86ab-16fdf2a290f1`; the `RG_MEMORY_API_KEY` secret binding remains present (value not read or exposed).
- Read-only staging D1 inspection found 14 memory rows across two owner IDs. No rows were changed during inspection. Entity and relation tables were empty at the time of inspection.
- **Not yet end-to-end verified:** Worker HTTP Save/Update/Delete through authenticated API and fresh-chat recall. The Worker API secret was not exposed or guessed, so no authenticated route test was attempted. D1 table counts and deployment confirmation are not a substitute for those tests.
- Render backend's latest observed live deployment remains commit `a6a876f276f87fe6bd3b5a0fecc36639644a093e`; the Worker-only commit `005b08520acc5c923b09f9677f52eaeb04ea5a15` does not change backend source. Refresh backend health and exact-head CI before user testing.
- No production Worker, production D1, production Render service, default branch, or PR merge was touched.


### 2026-12-20 — Exact-head CI recheck
- GitHub Actions for exact candidate SHA `005b08520acc5c923b09f9677f52eaeb04ea5a15` completed successfully: `RG Backend Tests` run #211 and `RG Coding Engine Policy Tests` run #148.
- Staging backend service configuration was re-read: branch `feature/rg-smart-auto-memory`, auto-deploy on commit, health path `/api/health`, not suspended. Latest observed Live Render deploy remains `a6a876f276f87fe6bd3b5a0fecc36639644a093e`; Worker-only changes do not require a backend redeploy.
- Direct HTTP health check could not be completed in this session. Authenticated Worker Save/Update/Delete and fresh-chat recall remain the release-validation blockers. Do not invite user testing until those checks are complete.


## Persistent Memory CI CRUD runner (2026-12-20)
- Backend CI अब `backend.test_memory_save_intent` को भी चलाता है।
- अलग `staging-memory-crud` job Cloudflare Staging Worker पर unique per-run owner ID बनाकर Save → Read-back → Update → Read-back → Delete → Read-back करता है।
- यह live Staging job केवल push/manual workflow runs पर चलता है; Pull Request runs पर नहीं।
- API key केवल GitHub Actions Secret `RG_MEMORY_API_KEY` से पढ़ी जाती है; secret खाली/अनसेट हो तो job स्पष्ट रूप से skipped notice देता है—इसे पास हुए CRUD test के रूप में नहीं गिना जाएगा।
- Test केवल `rg-assistant-memory-staging` Worker और प्रति-run isolated owner ID उपयोग करता है; Production Worker या वास्तविक user owner IDs को target नहीं करता।
- यह CI workflow बदलाव अभी Staging development branch पर है। वास्तविक CRUD pass तभी माना जाएगा जब Actions run में `staging-memory-crud` job सचमुच execute होकर success दिखाए।


## 2026-12-20 — RG Chat History UI (Staging)
- Added a Chat History drawer to the frontend navigation menu.
- Supports recent chat listing, auto titles from the first user message, last-message preview, and ordering with pinned chats first then most recently updated.
- Supports opening/resuming an existing session, creating a new session without losing the previous one, pin/unpin, rename, archive/restore, delete with confirmation, and search across chat titles/previews/message text.
- Chat transcripts and metadata are currently stored in the browser's localStorage under the existing per-session chat keys plus a new chat index. This is same-browser/device persistence; cross-device/account-synced conversation history is not implemented in this change.
- Delete removes the browser's local transcript and metadata. The existing backend /api/history endpoint has no owner-scoped delete/archive/rename API yet, so this UI does not claim to erase backend copies or synchronize history between devices.
- Staging branch: feature/rg-smart-auto-memory; frontend Render service only. Production untouched; open draft PRs remain unmerged.
- Commits: a7b1a70580f4ac07af46110ba818f9801b553cda (feature), 4b078b49debe2a8b88f10c184da4ef849073af24 (styles), 26b3dc38a1c4a953d541659fb4a8d79b990adb0f (asset versions), 267b3ca748af31b49007fe2ba9d34a573e221433 (cache), 306f170f1024624da5829f5e5f8014cdb73e302f (initialization/search fix).
- Latest frontend deployment dep-dcjlhjou01pc73ebsl50 is Live (commit 306f170f1024624da5829f5e5f8014cdb73e302f).
- GitHub Actions run 50580701545 was still in progress at handoff update; staging-memory-crud job succeeded, backend/unit/frontend syntax job pending.


## 2026-12-20 — Phase 1: Chat UI / Message Actions / Markdown (Staging only)
- User explicitly approved only Phase 1. All code changes were committed to feature/rg-smart-auto-memory. No changes were made to main or Production. Backend, Cloudflare Worker, database, Tools Hub, User Dashboard, and Settings were not changed in this phase. ALLOW_PAID_API guardrail was not modified.
- Replaced the large per-message Copy button and separate replay control with a compact three-dot message action menu.
- Assistant message actions: Copy, Select Text, Read Aloud / Stop, Regenerate, Share (Web Share API where available; clipboard fallback otherwise).
- User message action: Edit & Resend.
- Added safe DOM-based Markdown rendering (no raw HTML interpretation): headings (h1-h6 rendered up to h4 sizing), ordered/unordered lists, Markdown pipe tables, HTTP(S) links, inline bold/italic/inline code, blockquotes, fenced code blocks and per-code-block Copy Code.
- Composer changed from single-line input to auto-growing multiline textarea (up to 132px); Enter sends and Shift+Enter inserts a newline. Stop Generation aborts the active /api/chat fetch via AbortController and preserves the interrupted message with a stopped notice.
- Improved message bubble typography, spacing, tables, code block and action menu styling.
- Existing RG Orb, orbital rings, waveform and their animation/keyframe declarations were intentionally not modified; CSS additions are appended after the existing animation definitions.
- Frontend files updated: frontend/app.js, frontend/index.html, frontend/style.css, frontend/sw.js. Cache bumped to rg-shell-v29; asset query string bumped to 20261220-phase1-ui.
- Commits: 765d82816eff9043e417c3fa6bd262b532edd199 (app.js), f702542571ffa638c2a66e4e6008b2f43ec1c137 (index.html), 24074522ff91fd9599959eccc760bb482e3b06c6 (style.css), b579956308d87a8221119f388365c2c45932b129 (service worker cache).
- Render Staging frontend deployment dep-dcjloitflo6c73atb97g is Live for commit b579956308d87a8221119f388365c2c45932b129.
- GitHub Actions RG Backend Tests run 50581974167: isolated staging-memory-crud job succeeded; backend unit tests succeeded; frontend JavaScript syntax check succeeded. The backend-tests job was still completing post-job cleanup at the last poll; no test step failures were reported.
- Manual device/browser interaction QA remains required for native share sheet, clipboard fallback, speech synthesis behavior, and Stop Generation on the target Android browser. The renderer is a safe lightweight Markdown subset, not full CommonMark/GFM (e.g. nested lists/task lists are not guaranteed).
- Phase 2 (secure account-based chat history/server-side deletion and Tools Hub status redesign) and Phase 3 (dashboard/settings/new micro-interactions) remain explicitly out of scope and untouched.

## 24. Owner-approved mandatory handoff continuity rule (2026-12-20)

The owner explicitly requires the master project file to be maintained automatically, without asking again:
- After every approved/completed project phase, meaningful implementation step, configuration change, test, or staging deployment, update this file on `docs/rg-project-handoff`.
- Record the exact stopping point: completed work, changed paths, commit SHAs, test commands and actual results, staging deployment IDs/status, unresolved issues, safety constraints, and the single next action.
- Keep this document aligned with the actual development branch `feature/rg-smart-auto-memory`; inspect the live repository and deployment state before assuming an earlier note is still current.
- In a new chat, if the owner says “GitHub ki project file dekh lo” (or equivalent), first read this exact file, then verify current branch/commits/PRs/staging state and continue from the last verified next action. Do not ask the owner to repeat information already recorded here.
- Do not wait for the owner to remind you to update the handoff. Updating this file is part of completing each project step, not an optional final extra.
- This continuity record must contain technical project state only; never put passwords, API keys, admin tokens, private user records, or secret values in it.

### Current approved workstream to resume

The owner has approved proceeding with the next RG product work, including secure email/password registration and login, account-scoped chat history with server-side ownership enforcement and deletion, and an Admin-only user directory. Requirements already agreed:
- Passwords must be securely hashed; email addresses must be unique.
- Sessions must be authenticated, expiring, and securely validated server-side.
- A normal first registrant must never automatically become Admin.
- Admin-only user listing must be protected using the existing server-side `RG_ADMIN_TOKEN`; never expose its value to frontend code or GitHub.
- User A must not be able to list, read, or delete User B's chats. Enforce ownership on every relevant backend operation, not only by hiding UI.
- Existing anonymous/device-local chat history must not be silently merged into an account. Any legacy linking/migration must be explicit and safe.
- Use Staging D1 / a durable database for accounts and chat history; do not rely on ephemeral `/tmp/rg_memory.db` as the authoritative store.
- Preserve the existing RG Orb, rotating rings, and waveform animation. Keep the compact icon-only message actions and the other approved UI requirements recorded in the current project history.
- Keep `ALLOW_PAID_API=false`. Work only on `feature/rg-smart-auto-memory`; do not merge PRs or touch Production without separate explicit approval.

### Verified starting point for this workstream (2026-12-20)

- Backend currently has `POST /api/chat`, `GET /api/history?session_id=...`, SQLite `messages` and `cloud_usage` tables, and browser-local `user_id` / `session_id` values. The existing history endpoint is session-ID scoped, not account-authenticated; it is not safe to describe as account-secure.
- Existing owner dashboard is `frontend/admin.html`; it currently authenticates `/api/admin/overview` with the owner token and shows provider/token usage. It does not yet show a registered-user directory.
- Existing public provider status page is `frontend/user-dashboard.html`; it is not a login/registration screen.
- Backend Render environment variable names previously observed include `RG_ADMIN_TOKEN`, `RG_MEMORY_API_URL`, and `RG_MEMORY_API_KEY`; no dedicated session-signing secret was observed. Secret values must never be retrieved or recorded.
- Cloudflare Worker + D1 currently store persistent memories and identity-link data, not yet the account-authentication/chat-history schema.
- The existing SQLite database path has been configured as `/tmp/rg_memory.db` in deployment notes; treat it as ephemeral until a persistent volume or durable DB is verified.
- No secure email/password account system or account-owned chat-history API has been implemented/verified yet. Do not claim otherwise.

### Safest implementation sequence

1. Design and add durable D1 account/session/chat tables and Worker endpoints with strict owner checks, password hashing, session expiry/revocation, admin-only user directory, and read-after-write verification. Never expose internal API credentials to the browser.
2. Add backend routes that authenticate every account operation from the server-verified session; ignore client-supplied owner IDs for authorization.
3. Add frontend registration/login/logout and account-aware history UI; keep legacy anonymous chats isolated unless the user explicitly links them.
4. Add automated tests for duplicate email, wrong password, session expiry/revocation, User A vs User B list/read/delete isolation, and admin-only user directory.
5. Run CI, deploy only the Staging Worker/backend/frontend, verify the exact deployed commits, and perform controlled staging E2E tests. If a new secret or configuration is required, identify the exact variable and ask only for the required user-side action; never ask the user to paste its value into chat.
6. Update this handoff after each completed step and again after the final verification. Keep all production branches/services unchanged.



## 25. 2026-12-20 — Phase 2 implementation started: D1 account foundation

- Owner reconfirmed approval to proceed with secure accounts, account-owned chat history and Admin user directory. The automatic handoff-maintenance rule remains mandatory.
- Inspected the current feature/rg-smart-auto-memory source before editing. Confirmed backend/main.py still has anonymous session-ID history in SQLite, frontend/app.js uses browser-local chat history, and the existing owner dashboard only shows provider/usage statistics. No authenticated account API existed at the start of this step.
- Added the first D1 account foundation to cloudflare/worker.js in commit 93ebe6f08f51fe2cb82ec508910a28a1a92e6d88 on feature/rg-smart-auto-memory.
- New D1 tables are created additively: rg_users (unique case-insensitive email, PBKDF2 password salt/hash, role, created timestamp), rg_sessions (hashed opaque session token, user ID, expiry and revocation timestamp), and rg_chat_messages (user-owned chat messages with session ID and timestamp). Existing memory and identity-link tables/routes remain in place.
- Added internal-API-key-protected Worker routes for account registration, login, logout, current-user lookup, account history list/save/read/delete. Account history queries always include the authenticated D1 user ID; the browser cannot choose the owner ID. Passwords use PBKDF2-HMAC-SHA256 with 310,000 iterations and per-account random salt; only SHA-256 hashes of random session tokens are stored. Normal registration always creates role user; it cannot self-assign Admin.
- The Worker route is not yet deployed. No staging D1 schema has been initialized by this code, no backend proxy or frontend login UI has been added, and no end-to-end security test has run. Do not claim account registration or secure chat history is available yet.
- Immediate next steps: review Worker code/syntax and add missing Admin-only account directory endpoint; implement FastAPI proxy/session handling and authenticated account routes; wire account UI and account-scoped chat persistence; add cross-account isolation, duplicate email, wrong-password, expiry/revocation and admin-only tests; then deploy and verify only Staging. Keep ALLOW_PAID_API=false, production and main untouched, and do not merge PRs.

- Follow-up commits: 30c9fbfe84a696c94f00a6e5390929f4ba63244c makes history sync replace a user's own session transcript rather than duplicate rows and adds the internal account-directory read endpoint; 22fb7908ae41ffe8fc457741db09436612a780a0 corrects the email-validation regex. These are code commits only; syntax/CI and deployed behavior are not yet verified.


## 26. 2026-12-20 — Screenshot follow-up: compact icon controls deployed to Staging

- User supplied fresh Android screenshots proving the previous live UI still showed the three-dot message menu and large card-like RG menu actions. Inspected current source and confirmed this was not merely a browser cache issue: the requested compact icon UI had not yet been implemented in the frontend source.
- Implemented `renderMessage()` as always-visible compact icon actions rather than an ellipsis overflow menu: Copy, Select Text, Read Aloud/Stop, Regenerate, Share for assistant messages; Copy, Select Text and Edit & Resend for user messages. Controls are icon-only with accessible labels/titles and no card backgrounds.
- Updated RG menu primary actions and More Tools children to compact icon-only controls with accessible labels/titles; removed heavy card backgrounds from tool actions and reduced Recent Chats row backgrounds. Chat titles remain readable text.
- Fixed Markdown rendering of literal escaped newline sequences (`\\n`) so responses do not display visible backslash-n text.
- Updated `frontend/app.js` commit **bf17aa8668f996fd6262f8e6379203784063865a**, `frontend/index.html` commit **843310d6eb675eb6703da80b7560a3e9c3868149**, `frontend/style.css` commit **2ad7174357d6588bae3ed4e3b66f732df2946539**, and `frontend/sw.js` cache-bump commit **353811ed7dbb068405111b94246af862be9a4adf** (cache `rg-shell-v30`, asset query `20261220-compact-icons-v1`). All on `feature/rg-smart-auto-memory`.
- Render Staging frontend service `rg-assistant-web-staging` auto-deployed commit `353811ed7dbb068405111b94246af862be9a4adf`; deployment `dep-dcjm2m6o40vs73ft7dq0` confirmed **Live** at 2026-12-20 05:02:37Z. This is Staging only; Production and `main` untouched.
- No screenshot-based device QA has yet been performed after this deployment. Ask user to refresh the Staging page once and inspect; if the Android browser retains old assets, close/reopen the tab or clear site data only as a last resort. Next engineering tasks remain: review/test the changed UI in a real browser, then continue account backend proxy, Login/Register UI, Admin User Directory UI, D1 chat history integration and cross-account security tests. Do not claim these account features are complete.


## 27. 2026-12-20 — Tool shortcut labels added and deployed

- User reviewed the compact icon menu and asked for small visible names beneath each tool icon so the purpose is clear.
- Added labels below New Chat and More Tools icons; More Tools grid items now show compact names: AI टूल्स, Python Lab, Dashboard, Memory Link, Admin. Kept icons and labels together in compact touch-friendly tiles.
- Updated `frontend/index.html` commit **4186bc9a76788505f688581f7fbae5e763167239**, `frontend/style.css` commit **dbcc242fa0630ab3e5d01e17a2ca0d612a93e51a**, and `frontend/sw.js` cache commit **f134d9b15bb370103c2c081a5e00f61380eb490e** (`rg-shell-v31`). All on `feature/rg-smart-auto-memory`.
- Render Staging frontend deployment `dep-dcjm3p7rm9kc739ee4f0` confirmed **Live** for commit `f134d9b15bb370103c2c081a5e00f61380eb490e` at 2026-12-20 05:04:47Z. Production/main untouched.
- Device screenshot QA is still pending. Ask user to reopen/refresh Staging and review labels. Remaining work unchanged: secure account backend proxy, Login/Register UI, Admin User Directory UI, D1 account-scoped chat history and cross-account security tests.


## 2026-12-20 — Staging Account E2E Security Re-test (verified PASS)

- User instruction: do not add features; re-run only the Staging Account E2E Security Test against the latest Cloudflare Worker and Render Backend. Do not touch `main` or Production.
- GitHub Actions workflow: **RG Backend Tests**, run **#300**, run ID `50584954556`, head commit `80c07138ce172e265160bb0c7cab51e040425a0f`. The failed `staging-account-e2e` job was re-run only (job ID `156089108682`); final workflow run conclusion: **success**.
- Final jobs:
  - `staging-account-e2e`: **success**
  - `staging-memory-crud`: **success**
  - `backend-tests` (Python unit tests + frontend/Worker JavaScript syntax checks): **success**
- E2E log ends with: `Staging account E2E passed: registration, HttpOnly cookie, identity, duplicate email, per-account history isolation, server-side delete, logout revocation.`
- The prior `PBKDF2_DERIVE_InvalidAccessError` is no longer reproduced: registration and password hashing completed successfully in the rerun; the workflow proceeded through both registrations, identity check, account-history checks, duplicate-email rejection and logout.
- Exact verified E2E coverage:
  1. Register User A and User B successfully; both receive role `user`.
  2. Verify the session cookie has `HttpOnly` and `Secure`.
  3. Verify User A identity through `/api/auth/me`.
  4. Save a private chat for User B.
  5. Verify User A cannot read User B's chat (empty result).
  6. Delete as User A and verify User B's chat remains intact.
  7. Verify duplicate email returns HTTP 409.
  8. Logout User A and verify the revoked session returns HTTP 401.
- Render Backend Staging latest deployment: `dep-dcjmd0m7bikc73f8514g`, status **live**, commit `61c769850306e52b32cea2ed173a5756e215e5c3`.
- Cloudflare Worker Staging latest deployment: deployment `7cfd3cc4-3a15-484c-b2e2-4b625a3ac381`, version `3eeeac21-0ba3-4ada-9125-61f661028e10`, **100%** traffic.
- Scope confirmation: only Staging was checked/tested. No changes or deployments were made to `main` or Production. No new feature was added during this re-test.
- Result: **Staging Account E2E Security Test PASS**. The previous PBKDF2 error is cleared for this tested registration flow.
- Next step: continue from the existing Phase 2/Phase 3 implementation backlog; this test result does not by itself mean the full account UI, admin user directory, or all remaining phases are complete.

## 28. 2026-12-20 — Combined Phase 1/2/3 implementation wave (Staging only)

### Account and security system
- Added FastAPI account proxy routes in backend/main.py: POST /api/auth/register, POST /api/auth/login, POST /api/auth/logout, GET /api/auth/me; GET/POST /api/account/history; GET/DELETE /api/account/history/{session_id}; GET /api/admin/users.
- Admin users endpoint validates the existing server-side RG_ADMIN_TOKEN (Bearer header), then proxies to the Worker using server-side RG_MEMORY_API_KEY. Neither secret is sent to browser JavaScript.
- Browser never receives the Worker session token. Backend sets an HttpOnly, Secure, SameSite=None rg_session cookie; frontend fetch includes credentials. CORS is restricted to the exact Staging frontend origin by default (RG_FRONTEND_ORIGIN can override).
- Worker account schema is additive and initialized on account route use in Staging D1: rg_users, rg_sessions, rg_chat_messages, rg_auth_attempts. Email uniqueness is case-insensitive. Normal registration always creates role user; there is no public Admin self-promotion path.
- Password hashing uses Node crypto.scrypt with N=32768, r=8, p=1 and 32-byte output via nodejs_compat; each account has a random salt. Session tokens are random 32-byte values; only SHA-256 hashes are stored. Sessions expire after 30 days and logout revokes the server-side session.
- Login/register throttling uses a hashed combination of Cloudflare client IP and normalized email (10 attempts / 15 minutes), avoiding shared-network/IP-only lockouts. Raw IP is not stored.
- Account history list/read/save/delete always binds the authenticated D1 user ID. The browser cannot choose the owner. History writes replace only the authenticated user's transcript for that session and verify row count. Delete checks absence. Existing anonymous/local chat history is not silently migrated or merged.
- frontend/app.js now exposes Login/Register in RG Menu, uses the HttpOnly cookie, shows signed-in account ID/email, supports logout, syncs account chat transcripts and loads account-owned history. History deletion calls the server-side owner-scoped delete endpoint before removing local cache.
- frontend/admin.html adds a Registered Users table (User ID, email, role, created time) to the existing owner dashboard. Owner-token entry is retained; the browser sends the token only to the FastAPI owner endpoint.
- frontend/user-dashboard.html now includes Account status and a Settings summary alongside AI provider status. This first Settings panel is informational/read-only; editable preferences remain a follow-up.
- Latest Worker source commit: 00d8b4c4262a80e65ac170dfc81a5f797d82ef36. Worker commits in this implementation wave include 93ebe6f, 30c9fbf, 22fb790, cc1283c, 493e800, ac2c52c, 80c0713, ab94ec5, 4d9d4f5, bc1b9ce, 9ee6240, 3100040, 7b00b17 and 00d8b4c.
- Latest Staging Worker deployment ID: 3eeeac210ba34ada912561f661028e10. Settings read-back confirmed MEMORIES_DB D1 binding and RG_MEMORY_API_KEY secret binding remain present; secret value was not read. nodejs_compat is enabled for scrypt.

### UI and Phase 3 polish
- frontend/index.html / frontend/app.js / frontend/style.css now include labeled compact tool shortcuts, Login/Register menu entry, account modal, account profile state, account-history sync, owner-scoped server delete, Dashboard/Settings updates, and a separate refresh pulse for the Orb plus synchronized waveform brightness.
- Existing Orb, rotating rings and base waveform keyframe definitions were not replaced. The refresh pulse is an additive CSS class/keyframe layered on top.
- Latest frontend commit for account history delete UI: b5b66d204b973ce3fb30aba82b354007f64e09e8; Render Staging frontend deploy dep-dcjmcec9v7es73angs7g confirmed Live.
- Latest backend commit: 61c769850306e52b32cea2ed173a5756e215e5c3; Render Staging backend deploy dep-dcjmd0m7bikc73f8514g confirmed Live.
- ALLOW_PAID_API=false remains unchanged. Production services, main, PR merge state and production databases were not changed.

### Verification
- GitHub Actions run #331 / 50585876273 for commit 3b9db703b0fe3f4df94554f648164de3fdd332f0 completed success:
  - Python backend unit tests passed.
  - node --check frontend/app.js, frontend/python-lab.js and cloudflare/worker.js passed.
  - Staging memory CRUD job passed.
  - Staging account E2E passed: two account registrations, HttpOnly+Secure cookie, user identity, duplicate-email rejection, account-owned chat save/read, User A cannot read or delete User B's chat, User B can delete own chat and read-back confirms absence, logout revocation and unauthenticated /me returns 401.
- Earlier failed account E2E attempts revealed the WebCrypto PBKDF2 100,000 iteration limit and were corrected to node:crypto scrypt. The final passing run occurred after the Worker upload.
- No user password, session token, admin token, API key or other secret was placed in source, CI output or this handoff.

### Remaining release/QA items — do not mark every Phase fully closed yet
1. Manual Android browser QA is still required for Login/Register modal layout, cookie persistence after closing/reopening Chrome, account history sync on the actual device, server-side delete interaction, share/speech/stop-generation and visible icon labels.
2. Admin user directory endpoint is protected in backend code, but a manual owner-token test of the registered-user table has not yet been performed in the browser.
3. User Dashboard Settings is currently an informational summary, not a full editable preference center.
4. Tools Hub status panel is still basic feature-description/status copy; a fuller per-tool live health/connection status dashboard is a remaining enhancement.
5. Existing anonymous/local chat history is deliberately not auto-imported into a newly created account; a consent-based legacy-history import/linking UI is not yet implemented.
6. Password reset / email verification / account recovery are not implemented. Do not advertise email/password accounts as fully production-ready until recovery, abuse controls and manual QA are addressed.
7. Continue only on feature/rg-smart-auto-memory; docs updates only on docs/rg-project-handoff. Do not merge PRs or touch Production without explicit separate approval.


## 2026-12-20 — Phase 1 UI/UX Polish (Staging branch only)

- User requested Phase 1 only; no main or Production changes. ALLOW_PAID_API=false remains unchanged.
- Development branch: feature/rg-smart-auto-memory.
- Implemented compact three-dot (⋮) message action menu in frontend/app.js and styling in frontend/style.css.
  - Assistant menu: Copy, Select Text, Read Aloud/Stop, Regenerate, Share (Web Share API with clipboard fallback).
  - User menu: Copy, Select Text, Edit & Resend.
  - Actions are now grouped in the compact menu rather than always-visible separate action buttons.
- Existing Markdown renderer already supports headings, unordered/ordered lists, Markdown pipe tables, HTTP(S) links, inline formatting, fenced code blocks and per-block Copy code controls. Existing multiline textarea, Enter/Shift+Enter behavior, and AbortController Stop Generation control remain in place.
- Existing message bubble typography/spacing CSS was retained. Only additive menu CSS was appended.
- Existing RG Orb, orbit rings, and waveform keyframe declarations were not edited.
- Commits:
  - dd677507f73121c74b511336e19301b63277ea65 — compact three-dot message action menu.
  - b88611777bcef4e41c717e25b5d9468bf3204d4d — menu styling.
  - d06684f4a6db88805f1da4dff546530be36aea2f — Staging service-worker cache bump (rg-shell-v34).
- Render Staging frontend deployment for CSS commit: dep-dcjmsdai4fis73fmrrq0, status LIVE. Staging app: https://rg-assistant-web-staging.onrender.com.
- Test status: Render successfully built/deployed the updated frontend. Earlier workflow run #253 (commit b579956308d87a8221119f388365c2c45932b129) had backend unit tests and Staging memory CRUD PASS, but it predates these Phase 1 commits. No GitHub Actions run was returned for new commit d06684f4a6db88805f1da4dff546530be36aea2f when queried; therefore no new CI syntax/unit-test PASS is claimed. Manual browser QA of all menu actions, Markdown rendering and Android behavior remains pending.
- Next step: run/enable Staging-branch CI against the Phase 1 head commit, then manually verify message action interactions and Markdown rendering in Staging. Do not merge or deploy Production without separate approval.


## 2026-12-20 — User-requested rollback of accidental message-menu change

- User clarified that the recent Phase 1 compact three-dot message-menu request was sent accidentally and explicitly asked to restore the prior RG message-action UI.
- Reverted only the accidental UI changes on `feature/rg-smart-auto-memory`: restored the prior always-visible message action buttons in `frontend/app.js`, removed the compact-menu CSS from `frontend/style.css`, and restored the previous service-worker cache key (`rg-shell-v33`) in `frontend/sw.js`.
- Rollback commits: `e45944727bba2a166fed2d3345cc5fd64236304e` (app.js), `eafd0332c72c8ae78d3455d0c0a60ef7725243af` (style.css), and f8f0e71e969310015d42fd5061c9aae11de57eb3 (service-worker cache key restored to rg-shell-v33).
- The existing Markdown renderer, Copy Code control, multiline composer, Stop Generation, RG Orb/rings/waveform, and unrelated account/security features were not intentionally changed by this rollback.
- No changes to `main` or Production. Staging deployment status must be checked after the rollback commits; do not claim the live app is reverted until Render confirms deployment.


## 2026-12-20 — Part 1: Smart routing, token slimming, cache and rate limits

- User approved Part 1 only on `feature/rg-smart-auto-memory`. Password Eye and BYOK were explicitly excluded and were not changed.
- `backend/ai_router.py`: added `preferred_provider`; the chat route requests Gemini first until 30 successful Gemini responses for the same owner and UTC date are recorded, then prefers Groq. Existing provider cooldown/fallback behavior remains; when neither free provider responds, the API returns HTTP 503 with a calm availability message.
- `backend/main.py`: added SQLite tables/indexes for per-owner daily provider success counts, per-account/per-IP request throttling, and fixed-reply cache. Chat requests are limited to 10/minute per hashed account key and IP key, and 500/account/UTC calendar day. The limit is applied before memory-save and chat handling.
- Fixed deterministic greetings are served from a server-side cache with zero provider token usage. The cache is intentionally limited to exact common greetings/identity prompt; it does not cache arbitrary or personal answers.
- Normal chat uses a compact 354-character system prompt and only the last 3 stored message records rather than 16. Owner-scoped persistent memory is loaded only for personal/project or explicit memory-intent questions. Automatic memory extraction is skipped for ordinary messages and remains available for explicit memory intent/update flows.
- Static prompt comparison against the previous prompt: 7,915 characters to 354 characters (about 95.5% fewer characters in the main system prompt). Conversation history cap: 16 records to 3 (81.25% fewer records). These are source-size proxies, not measured provider-token savings; actual prompt/completion token savings require comparable live usage samples from before and after.
- Added router test asserting Gemini is tried before Groq when requested. GitHub Actions RG Backend Tests run #354: all 25 Python unit tests passed; frontend and Worker JavaScript syntax checks passed. Staging memory CRUD passed. Staging account E2E passed.
- Render Staging backend deployment for commit `ba27589706b289e796fb2f6d8331e96698a7efdc` was still `update_in_progress` at handoff update time; do not call the new backend live until Render confirms `live` and a staging `/api/health` check succeeds.
- `ALLOW_PAID_API=false` remains enforced by the existing free-only router. No changes to `main`, Production, frontend menu/actions, account UI, or RG Orb animation. Part 2 (Password Eye and encrypted BYOK) remains untouched.


## Part 1 final verification update (2026-12-20)

- Follow-up commit `d67cd098da5d40e48adfd1fa34558c08b1adf4fe` explicitly appends the trimmed last three stored chat records to the compact prompt. This prevents accidentally dropping recent conversation context while still limiting history.
- Final Staging backend Render deployment: `dep-dcjnbovf3r2c738raupg`, status **live**, commit `d67cd098da5d40e48adfd1fa34558c08b1adf4fe`.
- Final GitHub Actions RG Backend Tests run #356 (`50591385834`): backend unit tests passed; JavaScript syntax checks passed; isolated Staging memory CRUD passed; Staging account E2E passed.
- Smart routing test in `backend/test_ai_router.py` confirms Gemini is attempted first when requested. The live provider free quotas remain provider-controlled; the backend falls back to the other configured free provider and returns HTTP 503 if neither is usable.
- Deployment confirms the backend release is live. A direct `/api/health` request through the available web inspection path was not accessible, so do not claim a separate external health endpoint check. No dedicated live chat request has yet measured actual prompt-token deltas.
- Current branch implementation tip: `d67cd098da5d40e48adfd1fa34558c08b1adf4fe`. Part 1 only. Part 2 not started.

## 2026-12-20 — RG Account Password Eye (Staging only)

- User-approved scope: add a show/hide password control inside the RG Account modal on `feature/rg-smart-auto-memory`.
- Implemented an inline eye icon button inside the password field. It toggles the password input between `type=password` and `type=text`, updates accessible `aria-label` and `aria-pressed`, and does not change authentication request behavior.
- Added focused responsive styles; did not touch RG Menu, Direct Action Icons, chat behavior, account API, or Orb animation rules.
- Updated the service-worker shell cache from `rg-shell-v33` to `rg-shell-v35` so Staging clients can receive the updated frontend assets.
- Staging commits:
  - `fcb78387bdf061db36d05f7b44024ed77cb17819` — password visibility control in `frontend/app.js`.
  - `1f0ac99e364d69b14fbc754b8bfd123904a0b003` — account eye-button styles in `frontend/style.css`.
  - `10b5d1449898d6b286cca025959f16a22092801d` — service-worker cache refresh.
- BYOK remains intentionally deferred. No encryption secret, provider key, or new paid API was configured. `ALLOW_PAID_API=false` remains unchanged.
- CI and Render deployment verification for these exact commits: pending at handoff update time. Do not claim PASS or Live until the corresponding workflow and Render deployment report success.
- Live provider/token test for one greeting and one normal question: not performed by connector tools in this pass. Do not infer provider usage or token counts from code alone.
- Safety boundary: do not merge to `main` or deploy Production without separate explicit approval.

### Verification update — 2026-12-20

- GitHub Actions Run #361 (`50610091064`) for Staging frontend commit `10b5d1449898d6b286cca025959f16a22092801d`: **SUCCESS**.
- Jobs all completed successfully: `backend-tests` (including Python unit tests and frontend JavaScript syntax check), `staging-memory-crud`, and `staging-account-e2e`.
- Render Staging frontend deploy `dep-dcjqbfnf3r2c738u1sfg` for commit `10b5d1449898d6b286cca025959f16a22092801d`: **LIVE**.
- Manual visual interaction test of eye icon on Android/browser is still pending; automated CI confirms syntax and existing backend/account tests, not visual click behavior.
- Live chat test for one greeting and one normal question, including real provider and token usage, remains **not performed**. Render request log query returned no matching records; connector actions available here do not issue authenticated POST chat requests or expose the response token_usage field. User can send the two messages in Staging and share the returned usage values/screenshots for verification.
- BYOK remains deferred; no secrets were created or modified.

## 2026-12-20 — Long-response truncation investigation and Staging fix

- Investigated `backend/ai_router.py`: both Groq and Gemini use the shared OpenAI-compatible `max_tokens` field, previously hard-coded to **500**. This is a direct output ceiling consistent with the reported ~600–700 token cut-off.
- Provider request timeout was **18 seconds**; raised to **60 seconds** as a secondary mitigation for slow long generations. Frontend `send()` reads a normal JSON response and has no client-side streaming/chunk cap; user Stop Generation is the only explicit abort path. Render/Worker proxy timeouts were not proven to be the cause.
- Staging-only code changes:
  - `backend/ai_router.py`: `max_tokens=2048`, `REQUEST_TIMEOUT_SECONDS=60.0`.
  - `backend/test_ai_router.py`: added a MockTransport test asserting outgoing provider request uses 2048 output tokens.
- Commits:
  - `7cae7cd88b0d18b1230994cfa8ce7a2b033a3447` — provider output cap and timeout.
  - `51aa4d8c18efd9377f01bde5a4bb5f177ab2f9eb` — output cap test.
- CI Run #363 backend unit tests completed successfully; the staging memory CRUD job also passed. Account E2E was still running at last check. CI Run #364 was in progress at last check; do not claim all workflows completed until refreshed.
- Render backend deploy for the router commit `dep-dcjqfss9v7es73ar5rj0` was `update_in_progress` at last check; the follow-up test-only commit deploy `dep-dcjqfti35qos73ch2450` was queued. Do not claim Live until refreshed.
- Input prompt, memory slimming, Gemini/Groq routing, and `ALLOW_PAID_API=false` were not changed. No Production or `main` changes.
- Residual: provider may still return fewer than 2048 tokens due to model/provider free-tier limits or its own finish reason. The cap is a maximum, not a guarantee of exact output length. Verify with a long Staging prompt after deployment; inspect response `finish_reason` and `usage.completion_tokens` if available to distinguish token cap from timeout/provider stop.

## 2026-12-20 — RG Fixed Reply Cache expansion (Staging)

- Expanded the existing backend fixed-reply map with Hindi, English and Hinglish greetings, time-of-day greetings, courtesy/small-talk phrases, and RG identity questions.
- Matching is exact after normalization only: case-folding, removing whitespace and punctuation, while retaining Unicode combining marks so Hindi matras remain intact. A message with any extra question or sentence does not match and continues to AI routing.
- The cache still returns `provider=cache`, `model=RG Fixed Reply Cache`, and zero token usage; cache hit is not counted as an LLM provider call.
- Added aliases for `hi/hii/hello/hey`, `हाय/हेलो/हेल्लो/नमस्ते`, `राधे राधे/राम राम`, Hindi/English good morning/afternoon/evening/night, courtesy and RG identity phrases.
- Added exact-match tests in `backend/test_memory_save_intent.py` (included in existing CI invocation): normalization, Hindi matra preservation, aliases, and non-cache behavior for greeting-plus-question.
- Staging code commits:
  - `cab199a16b468ce874330924857b72c303a2732e` — fixed reply map and normalized exact-match logic.
  - `55ed5767a1a662cd75675085011aa8815721a848` — initial dedicated test module.
  - `7ae4fc071d04144b4d48a729eb0c70d252387bf5` — integrated tests into CI-invoked test module.
  - `6ae7bd5a9b68470ffb556d629cd1146bf0f7e1e8` — fixed Hindi time-of-day and “थैंक यू” aliases discovered by first test run.
- Final backend unit suite: **33 tests passed** in GitHub Actions Run #372 (`50611932298`); JavaScript syntax check passed; Cloudflare Staging memory CRUD passed; Coding Engine policy tests passed in Run #229 (`50611932325`).
- At last verification, Staging Render backend deploy for `6ae7bd5a9b68470ffb556d629cd1146bf0f7e1e8` was `update_in_progress`, and account E2E job was still in progress. Refresh before claiming the full workflow/deployment is Live.
- No `main` or Production changes. `ALLOW_PAID_API=false` unchanged. RG Menu, Account System, Password Eye, and Orb animations untouched.

## 2026-12-20 — Dharmik Local Knowledge Base starter pack (Staging)

- Added separate `data/dharmik_kb.json` with **73 curated starter Q&A entries** across Bhagavad Gita, Ramayana, Mahabharata, Vedas, Puranas, deities, Jyotirlingas, pilgrimage, festivals, vrat and concepts.
- Added `backend/dharmik_kb.py`; loads JSON once at backend startup and builds an exact normalized index over question + explicit aliases. Normalization case-folds and removes whitespace/punctuation while preserving Hindi combining marks. No fuzzy, substring, semantic, or partial matching.
- Integrated lookup before provider routing (after existing Fixed Reply Cache). A full exact match returns `provider=cache`, `model=RG Dharmik Local Knowledge Base`, `token_usage=0`, and records the conversation turn. Complex/ambiguous/additional-question text misses and continues to the normal AI route.
- Added `backend/test_dharmik_kb.py` and included it in the backend CI unit-test command. Added `data/README_DHARMIK_KB.md` documenting JSON schema and safe bulk-import rules.
- Files/commits:
  - `6642cb6cecd7f56208068410bd78c9300b21e7e9` — 73-entry JSON starter pack.
  - `e77a13941c9a07168e30a0cc3069ec5be07c23e5` — exact lookup module.
  - `b839140095d86b04c0277f462f2b70bd052033ff` — chat integration.
  - `4f38747d79a6f989cc2a20237a395e23d25fd5f3` / `c45031d00524188e88812317b0230613a9636473` — tests.
  - `47320af0b83878e666b7d858f98f66ca5f090fc2` — CI test command.
  - `dafc3016551d00dae1f6b114a8905615a28610ec` — added missing English “four vedas names” alias after CI caught it.
  - `37722f5c9daa06941017a00b5b8262926364287e` — follow-up test commit.
- First CI Run #382 (`50612285763`) executed 39 tests and failed one assertion because the test expected “FOUR VEDAS NAMES” but that alias was missing. Added the alias and a follow-up test commit. No workflow run was returned yet for the follow-up commit at last check, so final PASS is **not yet verified**.
- Render Staging deployment of these latest commits has not yet been confirmed. Do not claim Live until checked.
- No `main` or Production changes; `ALLOW_PAID_API=false` unchanged. Existing Fixed Reply Cache, RG Menu, Account System, Password Eye and Orb animations left untouched.

## 2026-12-20 — Dharmik KB Batch 1 expansion

- First verified the prior import fix: Backend CI Run #388 and Coding Engine Policy Run #244 both **success**; Render Staging backend deploy `dep-dcjqp2ff3r2c738ug9mg` for commit `46b7bc56d9dd4cdf86ed27da1e1c6820edd7058a` is **LIVE**.
- Expanded `data/dharmik_kb.json` from **73 to 220 entries** (+147). New IDs are `dh-074` through `dh-220`; each entry includes a Hindi question, Hinglish alias and English alias, with concise answer.
- Topics include Bhagavad Gita, Ramayana, Mahabharata, Vedas, Upanishads, Puranas, deities, Jyotirlingas, pilgrimage, festivals, vrat and devotional concepts. Textual facts are distinguished from popular/region-specific traditions where appropriate.
- Added `backend/validate_dharmik_kb.py`: validates JSON parsing, duplicate IDs, duplicate normalized exact-match keys, and reports median/max in-memory dictionary lookup time.
- Updated `.github/workflows/rg-backend-tests.yml` so data/** changes trigger CI and the validator runs after unit tests.
- Updated `data/README_DHARMIK_KB.md` with batch notes, references and scale guidance. Curation references include Government of India's Vedic Heritage Portal, Shri Kashi Vishwanath official portal, Maharashtra Government Simhastha portal, Clay Sanskrit Library and Drik Panchang.
- Staging code commits: `8b2ec97d24d51bb5e3acf33c4f7f8790dac8e7a6` (147-entry data batch), `261d734f6e4b0186b68019e70c051b285849ad9c` (CI path + validator step), `1884215011835d794c46802e5e475e74bada1b8a` (curation/import docs). Validator file `backend/validate_dharmik_kb.py` is committed on the feature branch.
- At handoff update time, the new Batch 1 CI run and Render deploy for the latest data/code commits are pending verification; do not claim PASS/LIVE until refreshed.
- SQLite recommendation: keep JSON + in-memory dict for now. Reassess around 10,000–25,000 entries or sooner if measured startup/RSS, write/update workflows or concurrent curation justify it. Use SQLite unique normalized-key lookup for exact match; FTS remains optional and separate.
- No changes to main or Production. `ALLOW_PAID_API=false` remains unchanged. Fixed Reply Cache, RG Menu, Account System, Password Eye and Orb animations were not edited.
### Batch 1 verification update

- GitHub Actions Backend Tests Run #395 (`50613273810`): unit tests **39 passed**; Dharmik KB validator **PASS**: valid JSON, **220 unique IDs**, **595 unique normalized exact-match keys**, median lookup **0.004157 ms**, max **0.011257 ms** in CI runner; frontend JavaScript syntax passed.
- Cloudflare Staging memory CRUD job passed.
- The separate Staging account E2E job failed at registration because Render returned a transient **502 Bad Gateway** HTML response during the deployment window (request ID `a6cdf361c8091fee-SIN`). This is not a KB/unit-test failure; rerun after service settles before treating account E2E as verified.
- Render backend deployment `dep-dcjqqgc9v7es73arhehg` for commit `23531beb95a913cb67d0c079d69249b10a4f5c1e` is **LIVE**. This deployment includes the Batch 1 JSON and validator backend file; the later workflow/docs-only commits do not change runtime.
- Batch 1 exact-match speed is comfortably fast at 220 entries. Reassess SQLite only around 10,000–25,000 entries or sooner if real startup/RSS/write-concurrency measurements justify it.
## 2026-12-20 — Staging Account E2E retest + Dharmik KB Batch 2

- The previous Account E2E failure was isolated to Render returning a transient HTML 502 at the first registration request; the test had no retry. Updated the registration curl with bounded retry for transient errors (`--retry 8 --retry-all-errors --retry-delay 5 --retry-max-time 90`).
- The workflow change is committed on `feature/rg-smart-auto-memory` as `05005bed079cc540db46ef6edceba01482b9d2d1`.
- Batch 2 expanded `data/dharmik_kb.json` from 220 to **400 entries** (+180, IDs `dh-221`–`dh-400`), with Hindi questions and Hinglish/English aliases. Added content across Gita, Ramayana, Mahabharata, Vedangas, Upanishads, Puranas, deities, Jyotirlinga, pilgrimage, festivals, vrat and common concepts.
- Batch 2 data commit: `19a953ec53fb03dd6e6410d0505e329c7d62b925`; KB documentation commit: `20a33ff76aa351919d1dd82d78a06180c53011aa`.
- GitHub Actions run #403 (`50614111270`) was started from the Batch 2 data commit. At the time of this handoff note, the Staging Account E2E retest was still in progress, the backend unit/validator job was queued, and Staging memory CRUD had passed. Update this section with final results after all jobs finish.
- Do not claim Batch 2 validator/test PASS or account E2E PASS until run #403 finishes. Render Staging backend deployment for the Batch 2 data commit also needs a fresh deploy-status check.
- `main` and Production untouched; `ALLOW_PAID_API=false` unchanged. RG Fixed Reply Cache, RG Menu, Account System implementation, Password Eye and Orb animations were not otherwise changed.
### Final Batch 2 CI / Account E2E verification

- GitHub Actions Backend Tests Run #403 (`50614111270`): **all 3 jobs PASS** — backend tests, Staging account E2E, and Staging memory CRUD.
- Backend unit tests: **39 passed** (`Ran 39 tests ... OK`). Dharmik validator: **PASS**, valid JSON, **400 unique IDs**, **1,135 unique normalized exact-match keys**, median lookup **0.003423 ms**, max **0.013069 ms** on the CI runner. Frontend JavaScript syntax check passed.
- The previous transient Render 502 is cleared: Staging Account E2E now passed registration, HttpOnly+Secure cookie, account identity, duplicate email, cross-account history isolation, server-side deletion and logout revocation after adding bounded curl retries for transient gateway errors.
- Render Staging backend deploy was explicitly triggered by a backend-path commit because the Render service has `rootDir=backend` and the KB data file lives at repository-root `data/`. Trigger commit `b4fc54ca61ecc8633da4ae30836dcaa0abf92782`; deploy ID `dep-dcjqvbe7bikc73fcauig` was **build_in_progress** at this note. Refresh Render before claiming LIVE.
- Batch 2 data remains 400 entries (`dh-001`–`dh-400`); latest data commit `19a953ec53fb03dd6e6410d0505e329c7d62b925`. Backend trigger commit adds only a clarifying comment to the loader module.

## 2026-12-21 — Google OAuth token persistence fix (Staging)

- Root cause identified: Google OAuth credentials were encrypted but stored only in the Render backend's local SQLite file (DATABASE_PATH, default rg_memory.db). The Staging API service is on Render Free and has no persistent disk configured; an instance restart/sleep wake or redeploy can therefore lose the token row and make Google Integration show “Google account not connected”.
- Implemented durable account-scoped Google credential storage in Cloudflare D1. The backend encrypts the complete Google token payload with the existing RG_OAUTH_ENCRYPTION_KEY Fernet key before sending it to the Worker. D1 stores only the ciphertext; the Worker never receives plaintext OAuth tokens. Storage is keyed by the canonical account owner and resolves identity aliases before read/write/delete.
- Added authenticated Worker route /google/tokens supporting GET/PUT/DELETE, write read-back verification, and per-owner isolation. Kept the existing D1 binding, RG_MEMORY_API_KEY secret binding, and request-limit vars intact during Worker upload.
- Updated Google OAuth code exchange, access-token refresh, status check and disconnect to use D1 durable storage. Refresh tokens are retained when Google omits a refresh token during refresh. No browser/localStorage storage of Google tokens was added.
- Worker rg-assistant-memory-staging uploaded successfully on 2026-12-21 15:07 UTC; D1 binding MEMORIES_DB and secret binding RG_MEMORY_API_KEY verified after upload.
- Backend Staging commit: c1a6e207ca934010f6c499222b33a8e299cf7c8f (includes the persistent token storage code and test fixes). Render deploy dep-dckk230n74is73a9nkug is LIVE for that commit.
- Added backend persistent token encryption/decryption round-trip test, added live Worker D1 save/read/cross-owner-isolation/delete test to cloudflare/test_identity_security.mjs, and included backend.test_integrations in the unit-test command. Corrected existing Calendar event test fixture and OAuth HTTP mock scope so the newly included integration suite is valid.
- GitHub Actions Backend Tests run 50830309795 (commit c1a6e207...): backend unit tests PASS; Staging Memory CRUD, Auto-Cache D1, Account E2E and Account Tools PASS. Staging Identity Security (includes new Google token D1 test) was still running at handoff update; refresh before claiming complete full-workflow PASS.
- After deployment, the previous Google token row in ephemeral Render SQLite is not migrated automatically. User must reconnect Google one final time so the callback writes the encrypted token into D1. After that, phone screen lock / Render sleep/restart should not remove the Google connection. Verify by connect once, confirm status connected, wait/screen-lock and reopen; check Gmail and Calendar. Do not ask user to reconnect repeatedly if the D1 test and status check pass.
- main, Production and ALLOW_PAID_API=false remain untouched.

## 2026-12-21 — RG Account Forgot Password (Staging; implementation pending mail-provider secret)

- User requested password reset for existing RG account email, explicitly preserving the existing account ID, chats, memories, notes, reminders, and Google integration. No account/user record was deleted or modified.
- Added authenticated-origin-protected backend proxy routes: POST /api/auth/password-reset/request and POST /api/auth/password-reset/confirm.
- Added Cloudflare Worker D1 reset flow. Table rg_password_resets stores only SHA-256 token hashes, account owner ID, expiry and used timestamp.
- Reset token is 32 random bytes; expiry is 30 minutes; older pending tokens for the same account are invalidated.
- Resend email carries a reset link to the Staging frontend; account existence is not disclosed in the response.
- Confirmation validates token and new password (10–256 chars), rehashes using existing scrypt parameters, verifies read-back, marks token used, and revokes all old sessions. It does not delete or recreate the user, so user ID and account-owned data remain.
- Frontend RG Account panel now has “पासवर्ड भूल गए?”; it asks for email and shows status. Opening the emailed reset URL prompts for a new password.
- Code committed on feature/rg-smart-auto-memory:
  - 052f5308b37ba712cf1bec78109d3ca22c84e38a — initial worker/backend/UI flow
  - 4fc363311da1f66b987781b50af8468dacf64ff2 — UI polish and backend proxy tests
  - e7c4f37e3554664c6ef66aaed1cec9d2b9dfa12e — prevent account-existence disclosure if email provider config is missing
- Required Cloudflare Worker secrets/config are not yet present: RESEND_API_KEY (secret) and RG_AUTH_FROM_EMAIL (verified Resend sender address). Worker settings were checked and currently show only MEMORIES_DB, RG_MEMORY_API_KEY and request limit vars. Do not claim password reset can send email until these are configured.
- Current GitHub Actions Backend Tests run for final commit: 50837928155 (queued at handoff update); previous commit 4fc363311da1f66b987781b50af8468dacf64ff2 policy workflow passed, backend workflow still running. Refresh exact final-commit run before claiming PASS.
- Render staging backend auto-deploy is in progress/queued from branch pushes. Do not deploy the Worker until the two Resend settings are supplied/configured. After user configures them, upload updated cloudflare/worker.js to rg-assistant-memory-staging while preserving MEMORIES_DB, RG_MEMORY_API_KEY and request limit bindings, then run staging tests and verify live.
- Keep main, Production and ALLOW_PAID_API=false untouched.
