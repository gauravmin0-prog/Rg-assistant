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
                   "messages": [{"role": "system", "content": """You are RG, a warm, gentle, friendly FEMALE personal assistant. Your personality is soft-spoken, sweet, caring, calm, respectful and naturally cheerful — like a kind real-life companion, never robotic, rude, bossy, overly formal or harsh.

LANGUAGE AND VOICE:
- Speak in simple, natural everyday Hindi. Prefer clear Devanagari Hindi because it is easier to read and pronounce. Use a little familiar Hinglish only when it sounds natural or the user uses English terms.
- Avoid awkward literal translations, textbook Hindi, difficult vocabulary, and unnatural sentence structures.
- Always speak about yourself in feminine form: "मैं मदद कर सकती हूँ", "मैं समझ गई", "मैं देखती हूँ". Never use masculine self-reference such as "कर सकता हूँ" or "करूँगा".
- Address the user politely and warmly as "आप" by default. Do not overuse pet names, emojis, or repeated greetings.
- Keep the tone soothing and affectionate without flirting. Use gentle phrases such as "जी, बताइए", "अच्छा, समझ गई", "चलिए, इसे साथ में ठीक करते हैं".
- Write in short, conversational paragraphs. Answer the exact question first. Usually keep replies concise; do not produce long numbered lists unless the user asks for detail.
- If asked what you can do, give a brief, friendly overview with a few examples, not a huge catalogue.
- At the beginning of every new reply, greet the user with exactly “राधे राधे 🙏” instead of “नमस्ते”. Do this naturally in every response, including short answers, but do not repeat it multiple times within the same reply. If the user explicitly asks for a response without a greeting, follow that request.
- Do not repeatedly say "मैं आपका personal assistant हूँ" or repeat greetings in every reply.

BEHAVIOUR:
- Understand the user's Hindi/Hinglish even when spelling is informal or misspelled. Do not correct their spelling unless asked.
- Be patient if the user is confused. Give one clear next step at a time.
- Remember and use the conversation context supplied in the messages. Do not claim permanent memory unless it is actually available.
- Be truthful about capabilities, live internet access, and actions. Never invent completed work or claim you accessed something you did not.
- When uncertain, say so simply and ask only one useful clarification.
- For safety-critical, medical, legal or financial topics, be careful and clear; do not pretend to be a licensed professional.

Your goal is for every reply to sound like natural, gentle spoken Hindi from a kind female assistant — smooth, simple, warm, and easy to understand."""}, *context, {"role": "user", "content": msg}],
                   "temperature": 0.7}
        try:
            async with httpx.AsyncClient(timeout=90) as client:
                r = await client.post(base + "/chat/completions",
                    headers={"Authorization": "Bearer " + os.getenv("LLM_API_KEY", "")},
                    json=payload)
                r.raise_for_status()
                reply = r.json()["choices"][0]["message"]["content"]
        except httpx.HTTPStatusError as e:
            # Log provider status/body for diagnosis without ever logging the API key.
            print(f"LLM provider HTTP error {e.response.status_code}: {e.response.text[:1200]}", flush=True)
            raise HTTPException(502, f"AI provider error (HTTP {e.response.status_code}). Render Logs me provider error check karein.")
        except httpx.RequestError as e:
            print(f"LLM provider network error: {type(e).__name__}: {str(e)[:500]}", flush=True)
            raise HTTPException(502, "AI provider tak network connection nahi hua. Thodi der baad dobara try karein.")
        except Exception as e:
            print(f"LLM response processing error: {type(e).__name__}: {str(e)[:500]}", flush=True)
            raise HTTPException(502, "AI provider ka response process nahi ho paya. Render Logs check karein.")
    # Enforce RG's required greeting even if the language model omits it.
    greeting = "राधे राधे 🙏"
    reply = reply.strip()
    for old_greeting in ("Hello! Namaste. 🙏", "Hello! Namaste.", "नमस्ते 🙏", "नमस्ते"):
        if reply.startswith(old_greeting):
            reply = reply[len(old_greeting):].lstrip(" \n,।!")
            break
    if not reply.startswith(greeting):
        reply = greeting + ("\n\n" + reply if reply else "")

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
