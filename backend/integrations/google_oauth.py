"""Google OAuth and Gmail/Calendar adapter. Secrets are environment-only; tokens are Fernet-encrypted at rest."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, sqlite3, time
from contextlib import closing
from urllib.parse import urlencode
import httpx
from cryptography.fernet import Fernet, InvalidToken

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
CALENDAR_API = "https://www.googleapis.com/calendar/v3"
SCOPES = ("openid", "email", "https://www.googleapis.com/auth/gmail.readonly",
          "https://www.googleapis.com/auth/gmail.compose", "https://www.googleapis.com/auth/calendar.events")

class IntegrationNotConfigured(RuntimeError): pass
class OAuthStateError(ValueError): pass

class GoogleOAuthService:
    provider_id = "google"
    def __init__(self, db_path: str):
        self.db_path = db_path

    def _config(self):
        client_id=os.getenv("GOOGLE_OAUTH_CLIENT_ID", "").strip()
        client_secret=os.getenv("GOOGLE_OAUTH_CLIENT_SECRET", "").strip()
        redirect=os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "").strip()
        state_secret=os.getenv("RG_OAUTH_STATE_SECRET", "").encode()
        key=os.getenv("RG_OAUTH_ENCRYPTION_KEY", "").strip().encode()
        if not all((client_id, client_secret, redirect, state_secret, key)):
            raise IntegrationNotConfigured("Google OAuth is not configured on this Staging environment.")
        try: Fernet(key)
        except (ValueError, TypeError) as exc: raise IntegrationNotConfigured("OAuth encryption key is invalid.") from exc
        return client_id, client_secret, redirect, state_secret, Fernet(key)

    def init_db(self):
        with closing(sqlite3.connect(self.db_path)) as con:
            con.execute("""CREATE TABLE IF NOT EXISTS rg_external_tokens (
                owner_id TEXT NOT NULL, provider TEXT NOT NULL, encrypted_payload BLOB NOT NULL,
                updated_at INTEGER NOT NULL, PRIMARY KEY(owner_id, provider))""")
            con.execute("""CREATE TABLE IF NOT EXISTS rg_oauth_states (
                state_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL, code_verifier TEXT NOT NULL,
                created_at INTEGER NOT NULL)""")
            con.commit()

    def make_state(self, owner_id: str, now: int | None = None) -> str:
        _,_,_,secret,_=self._config(); issued=int(now or time.time())
        payload=json.dumps({"o":owner_id,"iat":issued},separators=(",",":")).encode()
        body=base64.urlsafe_b64encode(payload).decode().rstrip("=")
        sig=base64.urlsafe_b64encode(hmac.new(secret,body.encode(),hashlib.sha256).digest()).decode().rstrip("=")
        state=body+"."+sig; verifier=base64.urlsafe_b64encode(os.urandom(48)).decode().rstrip("=")
        self.init_db()
        with closing(sqlite3.connect(self.db_path)) as con:
            con.execute("INSERT OR REPLACE INTO rg_oauth_states(state_hash,owner_id,code_verifier,created_at) VALUES(?,?,?,?)",
                        (hashlib.sha256(state.encode()).hexdigest(),owner_id,verifier,issued)); con.commit()
        return state

    def read_state(self, state: str, now: int | None = None) -> str:
        _,_,_,secret,_=self._config()
        try:
            body,sig=state.split(".",1); expected=base64.urlsafe_b64encode(hmac.new(secret,body.encode(),hashlib.sha256).digest()).decode().rstrip("=")
            if not hmac.compare_digest(sig,expected): raise OAuthStateError("Invalid OAuth state")
            payload=json.loads(base64.urlsafe_b64decode(body+"="*((4-len(body)%4)%4)))
            age=int(now or time.time())-int(payload["iat"]); owner=str(payload["o"])
            if age < 0 or age > 600 or not owner: raise OAuthStateError("Expired OAuth state")
            self.init_db()
            state_hash=hashlib.sha256(state.encode()).hexdigest()
            with closing(sqlite3.connect(self.db_path)) as con:
                row=con.execute("SELECT owner_id,code_verifier,created_at FROM rg_oauth_states WHERE state_hash=?",(state_hash,)).fetchone()
                if not row or row[0] != owner or int(row[2]) != int(payload["iat"]):
                    raise OAuthStateError("OAuth state was already used or is invalid")
                con.execute("DELETE FROM rg_oauth_states WHERE state_hash=?",(state_hash,)); con.commit()
            return owner, row[1]
        except OAuthStateError: raise
        except Exception as exc: raise OAuthStateError("Invalid OAuth state") from exc

    def authorization_url(self, owner_id: str) -> str:
        client_id,_,redirect,_,_=self._config()
        state=self.make_state(owner_id)
        with closing(sqlite3.connect(self.db_path)) as con:
            row=con.execute("SELECT code_verifier FROM rg_oauth_states WHERE state_hash=?",(hashlib.sha256(state.encode()).hexdigest(),)).fetchone()
        verifier=row[0]
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        params={"client_id":client_id,"redirect_uri":redirect,"response_type":"code","scope":" ".join(SCOPES),
                "access_type":"offline","prompt":"consent","include_granted_scopes":"true","state":state,
                "code_challenge":challenge,"code_challenge_method":"S256"}
        return GOOGLE_AUTH+"?"+urlencode(params)

    def save_tokens(self, owner_id: str, tokens: dict, now: int | None = None):
        *_,fernet=self._config()
        safe={k:tokens[k] for k in ("access_token","refresh_token","token_type","scope","expires_in","expires_at") if k in tokens}
        if not safe.get("access_token"): raise ValueError("Google did not return an access token")
        if safe.get("expires_in") and not safe.get("expires_at"): safe["expires_at"]=int(now or time.time())+int(safe["expires_in"])
        encrypted=fernet.encrypt(json.dumps(safe,separators=(",",":")).encode())
        self.init_db()
        with closing(sqlite3.connect(self.db_path)) as con:
            con.execute("INSERT INTO rg_external_tokens(owner_id,provider,encrypted_payload,updated_at) VALUES(?,?,?,?) ON CONFLICT(owner_id,provider) DO UPDATE SET encrypted_payload=excluded.encrypted_payload,updated_at=excluded.updated_at",(owner_id,"google",encrypted,int(now or time.time())))
            con.commit()

    def load_tokens(self, owner_id: str) -> dict | None:
        *_,fernet=self._config(); self.init_db()
        with closing(sqlite3.connect(self.db_path)) as con:
            row=con.execute("SELECT encrypted_payload FROM rg_external_tokens WHERE owner_id=? AND provider='google'",(owner_id,)).fetchone()
        if not row: return None
        try: return json.loads(fernet.decrypt(row[0]))
        except (InvalidToken,ValueError,TypeError): raise RuntimeError("Stored Google credentials could not be decrypted")

    def disconnect(self, owner_id: str):
        self.init_db()
        with closing(sqlite3.connect(self.db_path)) as con:
            con.execute("DELETE FROM rg_external_tokens WHERE owner_id=? AND provider='google'",(owner_id,)); con.commit()

    async def _persistent_tokens_request(self, method: str, owner_id: str, payload: dict | None = None) -> dict:
        """Store encrypted OAuth credentials in account-scoped Cloudflare D1, not ephemeral Render disk."""
        base = os.getenv("RG_MEMORY_API_URL", "").strip().rstrip("/")
        api_key = os.getenv("RG_MEMORY_API_KEY", "").strip()
        if not base or not api_key:
            raise IntegrationNotConfigured("Persistent Google credential storage is not configured.")
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.request(
                method, base + "/google/tokens", params={"owner_id": owner_id},
                headers={"Authorization": "Bearer " + api_key},
                json=payload if payload is not None else None,
            )
            response.raise_for_status()
            return response.json() if response.content else {}

    async def save_tokens_persistent(self, owner_id: str, tokens: dict, now: int | None = None):
        *_, fernet = self._config()
        safe = {k: tokens[k] for k in ("access_token", "refresh_token", "token_type", "scope", "expires_in", "expires_at") if k in tokens}
        if not safe.get("access_token"):
            raise ValueError("Google did not return an access token")
        if safe.get("expires_in") and not safe.get("expires_at"):
            safe["expires_at"] = int(now or time.time()) + int(safe["expires_in"])
        encrypted = fernet.encrypt(json.dumps(safe, separators=(",", ":")).encode()).decode("ascii")
        result = await self._persistent_tokens_request("PUT", owner_id, {"encrypted_payload": encrypted})
        if not result.get("ok") or not result.get("verified"):
            raise RuntimeError("Google credential persistence could not be verified")

    async def load_tokens_persistent(self, owner_id: str) -> dict | None:
        *_, fernet = self._config()
        result = await self._persistent_tokens_request("GET", owner_id)
        encrypted = result.get("encrypted_payload")
        if not encrypted:
            return None
        try:
            return json.loads(fernet.decrypt(str(encrypted).encode("ascii")))
        except (InvalidToken, ValueError, TypeError):
            raise RuntimeError("Stored Google credentials could not be decrypted")

    async def disconnect_persistent(self, owner_id: str):
        result = await self._persistent_tokens_request("DELETE", owner_id)
        if result.get("connected") is not False:
            raise RuntimeError("Google disconnect could not be verified")

    async def exchange_code(self, code: str, owner_id: str, code_verifier: str):
        client_id,client_secret,redirect,_,_=self._config()
        async with httpx.AsyncClient(timeout=20) as client:
            response=await client.post(GOOGLE_TOKEN,data={"code":code,"client_id":client_id,"client_secret":client_secret,"code_verifier":code_verifier,"redirect_uri":redirect,"grant_type":"authorization_code"})
            response.raise_for_status(); tokens=response.json()
        await self.save_tokens_persistent(owner_id,tokens); return {"connected":True,"provider":"google"}

    async def _access_token(self, owner_id: str) -> str:
        tokens=await self.load_tokens_persistent(owner_id)
        if not tokens: raise IntegrationNotConfigured("Google account is not connected.")
        if int(tokens.get("expires_at",0)) <= int(time.time())+60:
            client_id,client_secret,redirect,_,_=self._config(); refresh=tokens.get("refresh_token")
            if not refresh: raise IntegrationNotConfigured("Google connection needs to be re-authorized.")
            async with httpx.AsyncClient(timeout=20) as client:
                response=await client.post(GOOGLE_TOKEN,data={"client_id":client_id,"client_secret":client_secret,"refresh_token":refresh,"grant_type":"refresh_token"})
                response.raise_for_status(); renewed=response.json()
            renewed.setdefault("refresh_token",refresh); await self.save_tokens_persistent(owner_id,renewed); tokens=await self.load_tokens_persistent(owner_id)
        return str(tokens["access_token"])

    async def _request(self, owner_id: str, method: str, url: str, *, params=None, payload=None):
        token=await self._access_token(owner_id)
        async with httpx.AsyncClient(timeout=20) as client:
            response=await client.request(method,url,params=params,json=payload,headers={"Authorization":"Bearer "+token})
            response.raise_for_status(); return response.json() if response.content else {}

    @staticmethod
    def _decode_body_data(data: str, charset: str = "utf-8") -> str:
        """Decode Gmail's unpadded base64url payload using its declared MIME charset."""
        if not data: return ""
        try:
            raw = base64.urlsafe_b64decode((str(data) + "=" * ((4 - len(str(data)) % 4) % 4)).encode("ascii"))
        except (ValueError, TypeError, UnicodeEncodeError):
            try: raw = base64.b64decode(str(data) + "=" * ((4 - len(str(data)) % 4) % 4))
            except Exception: return ""
        for encoding in (charset, "utf-8", "windows-1252"):
            try: return raw.decode(encoding or "utf-8")
            except (LookupError, UnicodeDecodeError): continue
        return raw.decode("utf-8", errors="replace")

    @staticmethod
    def _mime_charset(part: dict) -> str:
        import re
        for header in part.get("headers") or []:
            if str(header.get("name") or "").lower() == "content-type":
                match = re.search(r'charset\s*=\s*["]?([^;"\s]+)', str(header.get("value") or ""), re.I)
                if match: return match.group(1).strip()
        return "utf-8"

    @staticmethod
    def _html_to_text(source: str) -> str:
        from html import unescape
        from html.parser import HTMLParser
        class TextExtractor(HTMLParser):
            def __init__(self):
                super().__init__(convert_charrefs=True); self.parts=[]; self.hidden=0
            def handle_starttag(self, tag, attrs):
                if tag in {"script","style","head"}: self.hidden += 1
                elif not self.hidden and tag in {"p","div","br","li","tr","h1","h2","h3"}: self.parts.append("\n")
            def handle_endtag(self, tag):
                if tag in {"script","style","head"} and self.hidden: self.hidden -= 1
                elif not self.hidden and tag in {"p","div","li","tr"}: self.parts.append("\n")
            def handle_data(self, data):
                if not self.hidden: self.parts.append(data)
        parser=TextExtractor()
        try:
            parser.feed(source or ""); parser.close()
            import re
            return re.sub(r"[ \t]+"," ",re.sub(r"\n[ \t]*","\n",unescape("".join(parser.parts)))).strip()[:20000]
        except Exception:
            import re
            return re.sub(r"\s+"," ",unescape(re.sub(r"<[^>]+>"," ",source or ""))).strip()[:20000]

    @classmethod
    def _extract_message_body(cls, payload: dict) -> str:
        """Decode inline Gmail MIME parts; async retrieval also handles attachment IDs."""
        plain, html_parts = [], []
        def walk(part):
            mime=str(part.get("mimeType") or "").lower()
            data=((part.get("body") or {}).get("data") or "")
            decoded=cls._decode_body_data(data,cls._mime_charset(part)) if data else ""
            if decoded and mime=="text/plain": plain.append(decoded)
            elif decoded and mime=="text/html": html_parts.append(decoded)
            for child in part.get("parts") or []:
                if isinstance(child,dict): walk(child)
        if isinstance(payload,dict): walk(payload)
        if plain: return "\n\n".join(x.strip() for x in plain if x.strip())[:20000]
        return cls._html_to_text("\n".join(html_parts)) if html_parts else ""

    async def _extract_message_body_async(self, owner_id: str, message_id: str, payload: dict) -> str:
        plain, html_parts = [], []
        async def walk(part):
            mime=str(part.get("mimeType") or "").lower(); body=part.get("body") or {}; data=body.get("data") or ""
            if not data and body.get("attachmentId") and mime in {"text/plain","text/html"}:
                attachment=await self._request(owner_id,"GET",GMAIL_API+"/users/me/messages/"+message_id+"/attachments/"+str(body["attachmentId"]))
                data=attachment.get("data") or ""
            if data and mime in {"text/plain","text/html"}:
                decoded=self._decode_body_data(data,self._mime_charset(part))
                if decoded.strip(): (plain if mime=="text/plain" else html_parts).append(decoded)
            for child in part.get("parts") or []:
                if isinstance(child,dict): await walk(child)
        if isinstance(payload,dict): await walk(payload)
        if plain: return "\n\n".join(x.strip() for x in plain if x.strip())[:20000]
        return self._html_to_text("\n".join(html_parts)) if html_parts else ""

    async def get_message(self, *, owner_id: str, message_id: str) -> dict:
        if not message_id or len(message_id) > 256:
            raise ValueError("A valid Gmail message ID is required")
        msg = await self._request(owner_id, "GET", GMAIL_API + "/users/me/messages/" + message_id,
                                  params={"format": "full"})
        headers = {h.get("name", "").lower(): h.get("value", "")
                   for h in (msg.get("payload") or {}).get("headers", [])}
        return {"id": msg.get("id", message_id), "thread_id": msg.get("threadId"),
                "from": headers.get("from", ""), "to": headers.get("to", ""),
                "subject": headers.get("subject", ""), "date": headers.get("date", ""),
                "snippet": msg.get("snippet", ""),
                "body": await self._extract_message_body_async(owner_id, message_id, msg.get("payload") or {})}

    async def list_messages(self, *, owner_id: str, unread_only: bool = False, limit: int = 10) -> list[dict]:
        q = "is:unread" if unread_only else "in:inbox"
        data = await self._request(owner_id, "GET", GMAIL_API + "/users/me/messages",
                                   params={"q": q, "maxResults": max(1, min(int(limit), 25))})
        result = []
        for row in data.get("messages", [])[:25]:
            result.append(await self.get_message(owner_id=owner_id, message_id=row["id"]))
        return result

    async def create_reply_draft(self, *, owner_id: str, message_id: str, body: str) -> dict:
        if not message_id or not body.strip(): raise ValueError("Message ID and reply body are required")
        msg=await self._request(owner_id,"GET",GMAIL_API+"/users/me/messages/"+message_id,params={"format":"metadata","metadataHeaders":["From","Subject"]})
        headers={h.get("name","").lower():h.get("value","") for h in msg.get("payload",{}).get("headers",[])}
        raw=f"To: {headers.get('from','')}\r\nSubject: Re: {headers.get('subject','')}\r\nIn-Reply-To: {msg.get('id','')}\r\nContent-Type: text/plain; charset=UTF-8\r\n\r\n{body}"
        encoded=base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")
        return await self._request(owner_id,"POST",GMAIL_API+"/users/me/drafts",payload={"message":{"raw":encoded,"threadId":msg.get("threadId")}})

    async def list_events(self, *, owner_id: str, time_min: str, time_max: str) -> list[dict]:
        data=await self._request(owner_id,"GET",CALENDAR_API+"/calendars/primary/events",params={"timeMin":time_min,"timeMax":time_max,"singleEvents":"true","orderBy":"startTime","maxResults":100})
        return [{"id":x.get("id"),"summary":x.get("summary","(बिना शीर्षक)"),"start":x.get("start"),"end":x.get("end"),"html_link":x.get("htmlLink")} for x in data.get("items",[])]

    async def create_event(self, *, owner_id: str, event: dict, confirmed: bool) -> dict:
        if not confirmed: raise PermissionError("Explicit user confirmation is required before creating a Calendar event.")
        if not str(event.get("summary","")).strip() or not event.get("start") or not event.get("end"): raise ValueError("Event summary, start and end are required")
        return await self._request(owner_id,"POST",CALENDAR_API+"/calendars/primary/events",payload=event)
