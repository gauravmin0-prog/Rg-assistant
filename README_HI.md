# RG Assistant

Mobile-first Hindi/Hinglish personal assistant starter: PWA frontend + FastAPI backend.

## Current status
- Responsive chat interface and installable PWA shell.
- FastAPI chat, history, SQLite memory endpoints.
- Optional OpenAI-compatible Qwen endpoint.
- Optional ElevenLabs speech endpoint. API keys stay on the server.
- This repository is source code only. It is not yet deployed and is not a signed APK.

## RG Free-First Skill Packs

The backend includes lightweight prompt-guidance skill packs inspired by the skill
categories in the user-provided Claude Free Map. Current packs: Coding & Debugging,
Documents & Office Files, Design & Visual Direction, Web App Testing,
Superpowers-style Planning, and Skill Creator.

- Public catalog: `GET /api/skills`
- Skills are selected from the user's message and added as response guidance.
- These packs do not independently run external tools, install Claude Code, or grant
  Claude/API access. Provider access remains Groq -> Gemini with the free-first policy.
- Skill, workflow, and router unit tests run in GitHub Actions via `.github/workflows/rg-backend-tests.yml`.
- The software workflow is a structured inspect → plan → implement → test → report process. RG must not claim it edited a repository or ran tests unless an actual connected tool performed that action.
- The frontend includes RG Python Lab (`frontend/python-lab.js`): Pyodide runs Python in a sandboxed, opaque-origin iframe with a 12-second timeout, 20,000-character input cap, no local file access, and CSP-restricted network access. The Python runtime loads from jsDelivr on first use; internet/CDN access is required. Only the standard library is supported by default; package installation is not enabled.
- The Python Lab can run code, run editable `unittest` cases, display stdout/stderr/errors, and send code plus observed output to RG for debugging. This is browser-side execution, not server-side execution and not autonomous repository editing. The iframe is discarded after each run. Never treat model-generated expected output as an executed test.
- Autonomous code edits from inside RG chat still require a separately secured GitHub App/OAuth integration and a separately isolated CI runner; do not place a personal access token in chat or expose it to the model.

## Backend setup
Use Python 3.11+ on a server/computer:
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --host 0.0.0.0 --port 8000
```
Set LLM_BASE_URL and LLM_MODEL for a reachable OpenAI-compatible model endpoint. Set ELEVENLABS_API_KEY only in the server environment.

## Frontend
Serve the frontend directory over HTTPS and set API_BASE_URL in frontend/config.js to the backend URL. Do not put secrets in frontend files.

## Android
Open the deployed HTTPS site in Chrome and choose Install app / Add to Home screen. A Play Store APK requires a separate Android build and signing step.

## Security and production notes
Before public deployment, restrict CORS to the real frontend domain, add authentication and rate limits, and use persistent database storage. The starter SQLite file on an ephemeral host is not durable.
