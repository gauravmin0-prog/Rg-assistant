# RG Assistant 2.0 — Technical & UX Audit तथा Fix List (Hindi)

**Audit तारीख:** 21 दिसंबर 2026  
**Scope:** Phase 01–05 का वर्तमान backend, frontend, Cloudflare Worker, tests और CI review  
**Branch:** feature/rg-smart-auto-memory  
**Mode:** Audit/documentation only. इस commit में कोई code, configuration, secret या deployment fix लागू नहीं किया गया।

## 1. Executive summary

Phase 01–05 के core components repository में मौजूद हैं: free-first AI router, account-scoped memory/identity, Dharmik KB और D1 Auto-Cache, Cloudflare usage meter, browser STT/TTS, optional ElevenLabs route और Staging CI checks। फिर भी कुछ gaps हैं जो “implemented” और “fully verified/reliable” के बीच हैं।

सबसे महत्वपूर्ण findings:

1. **High — Usage meter provider allowlist Phase 04 से पीछे:** Worker /usage/complete अभी केवल groq और gemini स्वीकार करता है, जबकि router Cerebras, OpenRouter और Local भी चला सकता है। Optional provider सफल होने पर completion 400 और backend 503 हो सकता है।
2. **High — CI में authenticated /api/chat + usage lifecycle E2E अधूरा:** मौजूदा staging-account-e2e account/history/logout test करता है; यह authenticated POST /api/chat और reserve/complete lifecycle assert नहीं करता।
3. **High — Optional ElevenLabs endpoint पर cost protection:** opt-in/key gate मौजूद है, पर route-level authentication, rate limit और text-length cap स्पष्ट नहीं दिखते।
4. **Medium — Cache/KB provider label:** provider=cache UI में Unknown बनता है।
5. **Medium — Worker schema lifecycle:** D1 tables/indexes request path पर IF NOT EXISTS से ensure होते हैं; explicit schema version/health check और usage contract test नहीं है।
6. **Medium — Git tree safeguard:** ba4e25b के incomplete tree से Render root directory backend गायब हुआ था और build fail हुआ।
7. **Medium — STT alias:** आईजी, आइजी और greeting हेलो आंटी मौजूद हैं; आरती / हेलो आरती अभी नहीं।

## 2. Priority legend

- **High:** reliability, privacy/security, paid usage, account isolation या live chat correctness को सीधे प्रभावित करता है।
- **Medium:** UX, observability, deployment safety या future provider enablement का महत्वपूर्ण gap।
- **Low:** polish, maintainability या efficiency सुधार।

स्थिति labels: **Confirmed** = current source/test में स्पष्ट; **Pending config** = code है, Staging config नहीं; **Needs live verification** = code मौजूद है, पर real device/session evidence अधूरा।

---

## 3. High priority — पहले address करें

### H-01. Usage meter provider allowlist अधूरा — Confirmed

**Files:** cloudflare/worker.js, backend/ai_router.py, backend/main.py

- Router का provider order groq → gemini → cerebras → openrouter → local है।
- Worker /usage/complete केवल ["groq","gemini"] स्वीकार करता है।
- Cerebras/OpenRouter/Local configure होने पर AI response के बाद Worker 400 Unsupported provider दे सकता है।
- Backend completion failure पर 503 करता है; upstream AI tokens खर्च हो चुके हो सकते हैं और reservation reserved रह सकती है।

**Suggested fix:** Worker allowlist/schema को router provider contract से align करें; provider mapping explicit रखें। Reservation expiry/reconciliation भी जोड़ें।

**Acceptance:** सभी पाँच providers के mocked complete cases; unsupported provider rejection; complete/cancel idempotency; failed completion cleanup/expiry।

### H-02. CI में authenticated /api/chat + usage reserve/complete E2E नहीं — Confirmed

**File:** .github/workflows/rg-backend-tests.yml

- staging-account-e2e registration, Secure/HttpOnly cookie, identity, cross-account history isolation, deletion और logout revocation test करता है।
- इस workflow में authenticated POST /api/chat या /usage/reserve → AI response → /usage/complete lifecycle assertion नहीं है।
- staging-auto-cache-d1 Auto-Cache persistence test है, usage-meter test नहीं।
- इसलिए 5/5 CI pass से usage meter और real authenticated AI chat की guarantee नहीं मिलती।

**Suggested fix:** Dedicated Staging chat E2E जोड़ें: login cookie के साथ /api/chat, non-empty reply, supported provider, reserve+complete D1 read-back; no-auth और account isolation भी test हों। Test actual chat request करे।

**Acceptance:** authenticated 200 + non-empty reply; no-auth 401; usage reservation/completion read-back; quota 429; fallback; failed request पर reservation leak न हो।

### H-03. Optional ElevenLabs paid endpoint पर abuse/cost guard — Confirmed gap; currently gated

**File:** backend/main.py — /api/speech, SpeechIn, elevenlabs_is_enabled

- Route तभी upstream request करता है जब RG_ELEVENLABS_ENABLED=true और key + voice ID मौजूद हों।
- Route पर स्पष्ट authenticated-account requirement, per-user/IP rate limit और text-length bound नहीं दिखता।
- Enable होने पर public/oversized requests paid usage बढ़ा सकते हैं।
- Staging में ElevenLabs enabled होने का प्रमाण नहीं; browser TTS default fallback है।

**Suggested fix:** default-off रखें; enable होने पर authenticated user, strict max characters, per-account/IP rate limit, timeout और response-size cap। API key कभी frontend में न भेजें। ALLOW_PAID_API=false न बदलें; ElevenLabs explicit opt-in policy अलग से documented/tested रहे।

**Acceptance:** disabled पर upstream call शून्य; unauthenticated reject; max length; rate limit; opt-in; missing key/voice; timeout; 401/402/429 handling।

### H-04. Chat POST retry idempotency — Confirmed known limitation

**Files:** frontend/app.js, backend/main.py, docs/PROJECT_HANDOFF_HI.md

- Frontend network failure पर health check के बाद POST retry करता है।
- पहली POST backend/provider तक पहुँचकर response browser में खो जाए तो retry duplicate AI request/token usage कर सकता है।
- Handoff में यह limitation दर्ज है; backend idempotency key/response replay नहीं दिखता।

**Suggested fix:** client request ID, account-scoped idempotency record और response replay लागू करें; usage reservation भी उसी ID से bind हो।

**Acceptance:** repeated/concurrent same ID पर एक provider call/एक reservation; cross-account isolation; retry-before-provider और retry-after-response-loss cases।

---

## 4. Medium priority — अगली planned fixes

### M-01. Auto-Cache / Dharmik KB provider label गलत — Confirmed

**Files:** backend/main.py early cache/KB returns; frontend/app.js renderMessage

- Fixed reply cache, Dharmik KB और D1 Auto-Cache में provider=cache आता है।
- UI केवल groq, gemini और local map करता है; बाकी Unknown दिखते हैं।
- Auto-Cache model में RG Auto-Cache • 0 tokens पहले से है, इसलिए Unknown • RG Auto-Cache • 0 tokens confusing/duplicative है।
- Dharmik KB model RG Dharmik Local Knowledge Base है, पर source label स्पष्ट नहीं।

**Suggested fix:** backward-compatible stable source enum दें: auto_cache, dharmik_kb, fixed_reply_cache, calculator. UI उसी enum से label करे।

**Acceptance:** exact source label for each local/cache response; AI provider labels unchanged; unknown fallback clear हो।

### M-02. STT “आरती” alias और greeting-only boundary — Confirmed

**File:** frontend/voice.js, frontend/test_voice.cjs

- Current normalizer standalone आईजी/आइजी को RG और greeting हेलो आंटी को हेलो RG करता है।
- आरती और हेलो आरती अभी mapped नहीं।
- Broad global replace नहीं होना चाहिए; आरती सामान्य नाम/शब्द भी है।

**Suggested fix:** केवल exact standalone token या tightly bounded greeting phrase में alias add करें। हेलो आरती → हेलो RG केवल greeting में; ordinary sentences में आरती preserve हो।

**Acceptance:** आरती, हेलो आरती, punctuation/spacing; negative cases “आरती की किताब”, “आंटी घर आईं” और दूसरे names।

### M-03. Phase 04 provider configuration अधूरी — Pending config

**File:** backend/ai_router.py + Staging environment

Current Staging observation:
- Configured: Groq, Gemini
- Not configured: Cerebras, OpenRouter (:free model + key), Local (LLM_LOCAL_BASE_URL)

Code में optional providers का path है, पर code presence live availability नहीं है।

**Suggested fix/config decision:** owner approval के बाद ही Staging env/secrets set करें। OpenRouter model में :free suffix अनिवार्य; Local endpoint reachable हो। Paid models configure न हों।

**Acceptance:** missing config graceful skip; provider order; 429/timeout cooldown; each optional provider success/failure; status में secrets न आएं।

### M-04. Worker schema/migration verification और route drift — Confirmed operational gap

**Files:** cloudflare/worker.js, cloudflare/wrangler.toml, cloudflare/test_auto_cache.mjs, workflow

- Worker request paths पर CREATE TABLE IF NOT EXISTS / index statements चलाता है; usage table भी usage request पर ensure होती है।
- Staging incident में /usage/reserve 404 और rg_usage_meter schema mismatch report हुआ था।
- Current CI में Auto-Cache test है, पर usage reserve/complete/cancel और D1 schema का dedicated contract test नहीं।
- Worker deploy success, schema correctness का प्रमाण अकेले नहीं है।

**Suggested fix:** हर Worker release के बाद route smoke test, D1 binding, table/columns/indexes, reserve → complete → read-back और cancel path verify करें। Schema version/migration ledger रखें। Production binding पर test न चलाएं।

**Acceptance:** fresh schema; upgrade; missing binding; wrong key; 404 route; D1 SQL error; quota 429; reserve/complete/cancel read-back।

### M-05. Worker hot-path schema creation/cold-start overhead — Confirmed design concern

**File:** cloudflare/worker.js

- Account routes पर accountTables() हर request में कई CREATE TABLE/INDEX IF NOT EXISTS statements चलाता है।
- Usage route भी table/index ensure करता है; memory/graph routes में schema ensure logic है।
- Repeatable IF NOT EXISTS safe है, पर हर request पर extra DB round trips/latency हो सकती है।

**Suggested fix:** versioned migration/deploy-time schema setup या consolidated readiness/version check। Runtime self-healing bounded हो।

**Acceptance:** cold/warm latency baseline; upgrade; parallel first requests; steady-state read में अनावश्यक schema mutation नहीं।

### M-06. Repo tree integrity safeguard — Confirmed past incident

**Files:** .github/workflows/rg-backend-tests.yml, docs/PROJECT_HANDOFF_HI.md

- ba4e25b incomplete Git tree से Render को root directory backend नहीं मिली।
- CI में required directories/files का explicit assertion नहीं दिखता।
- Docs-only commit में full parent tree preserve होना चाहिए।

**Suggested fix:** CI preflight में test -d backend, test -d frontend, test -f backend/main.py, test -f cloudflare/worker.js, required workflow/data checks और git ls-tree assertion जोड़ें।

**Acceptance:** missing path fixture fail; normal tree pass; docs-only commit में full tree preserved; Render root directory backend valid।

### M-07. Voice STT lifecycle UX — Needs device verification

**Files:** frontend/voice.js, frontend/app.js, frontend/index.html

- Web Speech API support check, hi-IN, interim results, start/stop, listening state और common permission/audio/network errors मौजूद हैं।
- Message submit path stopListening() और stopSpeech() करता है; mic, speak toggle और Stop controls मौजूद हैं।
- Web Speech recognition browser speech service/network पर निर्भर हो सकती है; “zero token” का मतलब LLM tokens नहीं, speech service/network independence नहीं।
- Android Chrome पर permission denied, no-speech, network loss और app-background transitions की automated UI/device coverage सीमित है।

**Suggested fix:** Android Chrome manual matrix और mocked browser tests; interim/final duplicate insertion, permission retry और background/end behavior verify करें।

### M-08. Voice test coverage में आरती absent — Confirmed

**File:** frontend/test_voice.cjs

- Tests unsupported browser, basic recognition, permission error, browser TTS और remote TTS fallback cover करते हैं।
- आरती alias/negative context cases नहीं हैं।
- Mic state/aria-pressed, toggle, stop, submit auto-stop और remote-audio cancellation का full UI integration test नहीं दिखता।

**Suggested fix:** alias positive/negative tests और mic/toggle/stop/auto-stop integration tests जोड़ें।

### M-09. ElevenLabs failure response logging — Medium privacy concern

**File:** backend/main.py /api/speech

- Error branch upstream response body के पहले 1000 chars log करती है।
- Key header log नहीं होता, लेकिन vendor body में echoed input/metadata हो सकता है।

**Suggested fix:** status, request ID और sanitized error category ही log करें; response body/user text/audio payload log न करें।

### M-10. Provider “Configured” बनाम live availability — Confirmed UX distinction

**Files:** backend/ai_router.py, frontend/app.js

- configured environment presence बताता है; live quota/availability की guarantee नहीं।
- UI में live availability request के समय check होने की सूचना है — यह सही है।
- Staging में केवल Groq/Gemini configured; बाकी pending config हैं।

**Suggested fix:** Configured / Ready / Cooldown / Last failure अलग labels; secrets/internal config UI में न दिखे।

### M-11. Usage reservation reconciliation — Confirmed resilience gap

**Files:** backend/main.py, cloudflare/worker.js

- Provider fallback पर cancel request होता है।
- AI success के बाद complete failure पर backend 503 करता है; bounded completion retry/read-back या cleanup job स्पष्ट नहीं।
- Reserved rows quota count में आती हैं; abandoned reservations temporary quota consume कर सकती हैं।

**Suggested fix:** reservation TTL, stale cleanup, idempotent finalize और bounded completion retry/read-back।

---

## 5. Low priority — polish/maintainability

### L-01. Voice mood mapping consistency
- Browser TTS mood rate/pitch mapping मौजूद है।
- ElevenLabs style values अलग हैं; rate/pitch semantics समान नहीं।
- Shared mood profile contract और browser/remote capability differences document करें।

### L-02. UI source metadata language
- Provider label English में है जबकि UI Hindi/Hinglish में। Source labels छोटे और consistent हों: RG Auto-Cache, Dharmik KB, RG Local, Groq आदि।

### L-03. Test organization
- Backend unittest/pytest-compatible, frontend Node VM और Worker scripts अलग हैं।
- Shared contract fixtures और consistent naming से regression diagnosis आसान होगा।

### L-04. Observability
- Provider cooldown/last_error/last_success diagnostics हैं।
- Route latency, reservation age, cache hit source, Worker D1 error category और deploy version को compact Staging diagnostics में जोड़ना उपयोगी होगा।
- Logs में secrets, raw prompts, session tokens या private memory content न हो।

---

## 6. Phase-wise audit snapshot

| Phase | Current implementation evidence | Remaining outcome |
|---|---|---|
| Phase 01 — Core assistant/chat | FastAPI chat, fixed replies/calculator, account/history, frontend chat UI | Authenticated chat CI E2E, idempotent retry |
| Phase 02 — Smart memory/identity | Worker sessions, owner-scoped memory, identity link/claim, graph routes; backend memory intent handling | Graph/identity edge cases and graph migration behavior remain explicit |
| Phase 03 — Dharmik KB/Auto-Cache | Local Dharmik KB, public-question eligibility, D1 Auto-Cache and persistence test | Source label; Worker schema/version smoke test; privacy eligibility regression |
| Phase 04 — Free-first providers | Groq/Gemini + optional Cerebras/OpenRouter :free/Local router, cooldown/fallback/status | Only Groq/Gemini configured in Staging; Worker usage allowlist must match provider set |
| Phase 05 — Voice/hands-free | Browser Web Speech STT, browser TTS, mood rate/pitch, optional ElevenLabs route, mic/toggle/stop | आरती alias; device UX tests; ElevenLabs auth/rate/size controls; TTS lifecycle tests |

## 7. Suggested fix order — decision aid only

1. H-01 Usage meter provider contract align.
2. H-02 Authenticated /api/chat + usage live E2E.
3. H-03 ElevenLabs paid-usage abuse guard (यदि opt-in route रखना है)।
4. H-04 Chat idempotency.
5. M-01 + M-02 Cache/KB labels और आरती greeting alias.
6. M-04 + M-06 Worker schema verification और Git tree/Render root safeguards.
7. M-05 + M-11 Worker schema hot path और reservation reconciliation.
8. M-07 + M-08 Android Chrome voice test matrix.
9. M-03 Optional provider config — explicit approval और free-tier validation के बाद।
10. M-09 + M-10 + Low items.

## 8. Future verification checklist

- [ ] Fix से पहले exact branch head और current Git tree verify करें।
- [ ] केवल feature/rg-smart-auto-memory पर commit करें।
- [ ] main, Production, production Worker/D1, production secrets और ALLOW_PAID_API=false untouched रहें।
- [ ] हर Worker code update के बाद Staging Worker version/deployment और MEMORIES_DB binding verify करें।
- [ ] rg_usage_meter table, required columns और index verify करें।
- [ ] /usage/reserve, /usage/complete, /usage/cancel smoke test + D1 read-back करें।
- [ ] Backend unit + frontend syntax/UI + Worker tests PASS।
- [ ] Backend CI के सभी 5 jobs PASS; skipped job को PASS न मानें।
- [ ] Policy CI PASS।
- [ ] Render Staging exact tested commit पर LIVE; root directory backend; /api/health HTTP 200।
- [ ] Authenticated /api/chat से HTTP 200 + non-empty reply verify करें; health check अकेला पर्याप्त नहीं।
- [ ] Provider result और usage completion दोनों verify हों।
- [ ] तभी Project Handoff update करें; उसके बाद अगली Phase।

## 9. Guardrails

- यह file audit/documentation मात्र है; listed fixes लागू नहीं किए गए।
- कोई merge नहीं।
- कोई Production deployment/configuration/secret update नहीं।
- ALLOW_PAID_API=false unchanged रहना अनिवार्य है।
- Optional Cerebras/OpenRouter/Local/ElevenLabs configuration को यह audit enable करने की अनुमति नहीं देता।


---

## 2026-12-21 — Approved fixes completed (Usage / Voice / Retry / Labels)

**Status:** Implemented on `feature/rg-smart-auto-memory`; final verification PASS. No merge.

### Implemented fixes

| Finding | Priority | Result |
|---|---|---|
| Usage meter provider allowlist | High | Worker `/usage/complete` accepts only the five known IDs: `groq`, `gemini`, `cerebras`, `openrouter`, `local`. Unknown values remain rejected. |
| ElevenLabs endpoint safeguards | High | `POST /api/speech` now requires verified account session, non-empty text, maximum 2,500 characters, and a process-local account-scoped limit of 8 requests / 60 seconds. Default remains disabled unless `RG_ELEVENLABS_ENABLED` is explicitly true and credentials are configured. Browser TTS remains default fallback. |
| Duplicate chat retry | High | Client prevents a second send while a request is pending. Network-failed POSTs are no longer automatically replayed after health check, because the first POST may already have reached the server. UI instructs user to inspect history before manual resend. |
| Cache provider labels | Medium | Assistant metadata distinguishes `RG Auto-Cache` and `Dharmik KB` instead of showing `Unknown`; all five live provider labels are recognized. |
| STT RG alias | Medium | Fixed escaped regex whitespace handling; recognizes Hindi `आईजी` / `आइजी`, greeting `हेलो आंटी` / `हेलो आरती`, and standalone `आरती`. Contextual `आरती` in ordinary phrases remains unchanged. |
| Chat response regression | High | Removed stale `daily_requests_used: daily + 1` response field; `daily` was undefined and caused a live `NameError` after usage reservation. |

### Test and live verification

- Backend unit suite: **67 tests PASS**; async ElevenLabs endpoint tests now use `IsolatedAsyncioTestCase` and are actually awaited.
- Frontend: `node --check` passed for app/voice/worker files; `frontend/test_voice.cjs` passed with RG transcript alias cases.
- Backend CI #532: **5/5 jobs PASS** — backend-tests, staging-account-e2e, staging-identity-security, staging-memory-crud, staging-auto-cache-d1. [Workflow run](https://github.com/gauravmin0-prog/Rg-assistant/actions/runs/50706840725)
- Policy CI #319: **1/1 PASS**. It ran on the immediately preceding code commit; the only later change was test isolation in `cloudflare/test_identity_security.mjs`. [Policy run](https://github.com/gauravmin0-prog/Rg-assistant/actions/runs/50706657914)
- Render Staging API deployed commit `57ee88df0dbeab701cf1fb0234be6eee3e74e897`, deployment `dep-dck7t2nf3r2c739e3k0g`: **LIVE**.
- Render logs after deployment: `GET /api/health 200`, authenticated `POST /api/chat 200`, and identity security requests completed successfully. CI authenticated chat test returned a non-empty reply after usage reservation.
- D1 Auto-Cache persistence, Memory CRUD, Account E2E, and identity security jobs all PASS.

### Guardrails and known limits

- `ALLOW_PAID_API = False` remains unchanged.
- No API keys, Worker secrets, Render environment variables, or D1 schema were changed in this fix batch.
- No main branch changes, Production deploys, or merges.
- ElevenLabs rate limit is process-local (current Staging service has one instance); if the service scales horizontally, move this limiter to shared D1/Redis before enabling ElevenLabs broadly.
- No real ElevenLabs call was made; the feature remains opt-in and browser TTS remains the default.


---

## 2026-12-21 — Phase 02 name auto-memory follow-up

**Priority: High — implemented; automated verification PASS; dedicated live name read-back remains pending.**

- Deterministic name extraction now handles “मेरा नाम वंदना है”, “I am Vandana”, “I'm Vandana”, and “My name is Vandana Sharma”.
- Direct name statements trigger an owner-scoped persistent-memory POST and exact ID/content read-back verification.
- Devanagari combining marks are accepted; question-shaped inputs and common non-name phrases are rejected.
- Current session context now includes the latest 8 messages.
- Tests: Hindi/English extraction, false-positive rejection, and chat wiring.
- Backend CI #537: 5/5 PASS; Policy CI #323: 1/1 PASS.
- Render API Staging current code commit `2ee7dcdc9e108b44456dea8c3397fd07921c5d5e`: LIVE; authenticated account/chat E2E passed.
- Remaining: perform one dedicated authenticated same-account live test (state name, then ask for it) and inspect the returned saved memory/read-back. Do not infer that a particular test user's name is already in D1 from general chat E2E.

## Phase 05 — voice and hands-free status reconciliation

**Status: implementation complete; automated CI and Staging deployment verified.**

- Browser Web Speech API Hindi STT, start/stop, listening/error states, browser TTS, mood-based rate/pitch, mute/Stop, and auto-stop/send protections are present in the deployed frontend.
- ElevenLabs is an authenticated, rate-limited, length-limited optional route; explicit opt-in and credentials are required. Browser TTS remains default.
- RG transcript aliases include “आईजी” / “आइजी”, greeting-only “हेलो आंटी” / “हेलो आरती”, and standalone “आरती”, while contextual “आरती” is preserved.
- Frontend voice regression tests and backend asynchronous speech safeguard tests pass. Backend CI #532 had 5/5 PASS; the latest branch-head Backend CI #537 also has 5/5 PASS, and Policy CI #323 has 1/1 PASS.
- Render Web Staging deployment `dep-dck7s6gn74is739q5nig` is LIVE; Render API Staging deployment `dep-dck835q35qos73cpb7p0` is LIVE.
- Manual Android Chrome microphone permission and physical recognition quality test remains pending. ElevenLabs is disabled by default and no credentials were configured or changed.
