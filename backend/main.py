import os, sqlite3, time, base64
from contextlib import closing
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()
DB = os.getenv("DATABASE_PATH", "rg_memory.db")
app = FastAPI(title="RG Assistant API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

def init_db():
    with closing(sqlite3.connect(DB)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS messages
          (id INTEGER PRIMARY KEY AUTOINCREMENT, role TEXT NOT NULL,
           content TEXT NOT NULL, created_at INTEGER NOT NULL)""")
        con.commit()

@app.on_event("startup")
def startup():
    init_db()

class ChatIn(BaseModel):
    message: str

class SpeechIn(BaseModel):
    text: str

@app.get("/api/health")
def health():
    return {"ok": True, "app": "RG Assistant"}

@app.get("/api/history")
def history():
    with closing(sqlite3.connect(DB)) as con:
        rows = con.execute("SELECT role, content, created_at FROM messages ORDER BY id DESC LIMIT 60").fetchall()
    return {"messages": [{"role": r, "content": c, "created_at": t} for r, c, t in reversed(rows)]}

@app.post("/api/chat")
async def chat(body: ChatIn):
    msg = body.message.strip()
    if not msg:
        raise HTTPException(400, "Message is empty")
    with closing(sqlite3.connect(DB)) as con:
        rows = con.execute("SELECT role, content FROM messages ORDER BY id DESC LIMIT 16").fetchall()
        context = [{"role": r, "content": c} for r, c in reversed(rows)]
        con.execute("INSERT INTO messages(role,content,created_at) VALUES(?,?,?)", ("user", msg, int(time.time())))
        con.commit()
    base = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    if not base:
        reply = "RG ka AI brain abhi connect nahi hai. Server par Qwen endpoint configure karein."
    else:
        payload = {"model": os.getenv("LLM_MODEL", "qwen/qwen3.8-27b"),
                   "messages": [{"role": "system", "content": "You are RG, the user’s personal assistant. Reply primarily in natural Hindi/Hinglish, warmly and clearly. Remember the conversation context supplied. Be honest about limitations and never claim actions you did not perform."}, *context, {"role": "user", "content": msg}],
                   "temperature": 0.7}
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                r = await client.post(base + "/chat/completions",
                    headers={"Authorization": "Bearer " + os.getenv("LLM_API_KEY", "")},
                    json=payload)
                r.raise_for_status()
                reply = r.json()["choices"][0]["message"]["content"]
        except Exception:
            raise HTTPException(502, "AI provider se connection nahi hua. Render me LLM_API_KEY, model aur provider settings check karein.")
    with closing(sqlite3.connect(DB)) as con:
        con.execute("INSERT INTO messages(role,content,created_at) VALUES(?,?,?)", ("assistant", reply, int(time.time())))
        con.commit()
    return {"reply": reply}

@app.post("/api/speech")
async def speech(body: SpeechIn):
    key = os.getenv("ELEVENLABS_API_KEY", "")
    voice = os.getenv("ELEVENLABS_VOICE_ID", "")
    if not key or not voice:
        raise HTTPException(503, "ElevenLabs credentials server environment me set nahi hain")
    try:
        async with httpx.AsyncClient(timeout=90) as client:
            r = await client.post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice}",
                headers={"xi-api-key": key, "Content-Type": "application/json"},
                json={"text": body.text, "model_id": "eleven_multilingual_v2",
                      "voice_settings": {"stability": 0.5, "similarity_boost": 0.8}})
            r.raise_for_status()
            return {"audio_base64": base64.b64encode(r.content).decode(), "mime_type": "audio/mpeg"}
    except Exception:
        raise HTTPException(502, "ElevenLabs speech request failed")
