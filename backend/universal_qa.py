"""Universal public-question normalization and privacy-safe local auto-cache."""
from __future__ import annotations
import re, sqlite3, time, unicodedata
from contextlib import closing
ALIASES = {
"bholenath":"shiv","mahakal":"shiv","mahadev":"shiv","shankar":"shiv","shiva":"shiv","shivji":"shiv","shiv ji":"shiv",
"भोलेनाथ":"शिव","महाकाल":"शिव","महादेव":"शिव","शंकर":"शिव","शिवजी":"शिव","शिव जी":"शिव",
"kanha":"krishna","kanhaiya":"krishna","madhav":"krishna","govinda":"krishna","gopal":"krishna","shyam":"krishna",
"कान्हा":"कृष्ण","कन्हैया":"कृष्ण","माधव":"कृष्ण","गोविंद":"कृष्ण","गोपाल":"कृष्ण","श्याम":"कृष्ण",
"kashi":"varanasi","banaras":"varanasi","काशी":"वाराणसी","बनारस":"वाराणसी"}
_WRAPPERS = (
r"\bplease\b",r"\bcan you\b",r"\btell me\b",r"\bexplain\b",r"\bwho is\b",r"\bwhat is\b",
r"\bwhat are\b",r"\bwho was\b",r"\bdefine\b",r"\babout\b",r"\bkaun hai\b",r"\bkon hai\b",
r"\bkya hota hai\b",r"\bkya hai\b",r"\bke baare mein\b",r"\bke bare mein\b",
r"\bke baare me\b",r"\bke bare me\b",r"\bbatao\b",r"\bsamjhao\b",
r"\bकौन है\b",r"\bक्या होता है\b",r"\bक्या है\b",r"\bके बारे में\b",r"\bबताओ\b",r"\bसमझाओ\b")
_PERSONAL = re.compile(
r"(?:^|\s)(?:i|me|my|mine|myself|we|our|us|you|your|yours|yourself|meri|mera|mere|mujhe|mujhko|main|mai|ham|hum|hamara|hamari|"
r"हम|मैं|मुझे|मेरा|मेरी|मेरे|हमारा|हमारी|पापा|पिता|माता|माँ|मम्मी|भाई|बहन|पत्नी|पति|बेटा|बेटी|परिवार|"
r"father|mother|mom|dad|brother|sister|wife|husband|son|daughter|family|password|पासवर्ड|otp|pin|"
r"account|अकाउंट|खाता|bank|बैंक|email|ईमेल|phone|मोबाइल|फोन|address|पता|private|personal|login|लॉगिन|"
r"username|user\s?id|मेरी\s+जिंदगी)(?:$|\s)",re.I)
_REALTIME = re.compile(r"\b(?:today|tonight|tomorrow|now|latest|current|live|weather|price|stock|news|near me|book|buy|sell|send|call|message)\b|(?:आज|अभी|कल|ताजा|लेटेस्ट|मौसम|भाव|कीमत|लाइव|बुकिंग)",re.I)
def _clean(value: str) -> str:
    value=unicodedata.normalize("NFKC",str(value or "")).casefold().replace("'"," ")
    value=re.sub(r"[^\w\s]"," ",value,flags=re.UNICODE)
    return re.sub(r"\s+"," ",value).strip()
def normalize_universal_question(value: str) -> str:
    text=_clean(value)
    for pattern in _WRAPPERS: text=re.sub(pattern," ",text,flags=re.I)
    text=re.sub(r"\b(?:ji|jee)\b"," ",text)
    text=re.sub(r"\s+"," ",text).strip()
    for alias,canonical in sorted(ALIASES.items(),key=lambda pair:len(pair[0]),reverse=True):
        text=re.sub(rf"(?<!\w){re.escape(_clean(alias))}(?!\w)",canonical,text,flags=re.I)
    return re.sub(r"\s+"," ",text).strip()
def is_public_cache_eligible(question: str) -> bool:
    raw=str(question or "").strip()
    if not raw or len(raw)>500 or _PERSONAL.search(raw) or _REALTIME.search(raw): return False
    normalized=normalize_universal_question(raw)
    if not normalized or len(normalized)<2: return False
    if re.search(r"\b(?:remember|forget|memory|मेमोरी|याद रखना|सेव करो|save this)\b",raw,re.I): return False
    return True
def init_auto_cache(db_path: str) -> None:
    with closing(sqlite3.connect(db_path,timeout=10)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS auto_cache (
        normalized_key TEXT PRIMARY KEY, original_question TEXT NOT NULL,
        reply TEXT NOT NULL, created_at INTEGER NOT NULL)""")
        con.execute("CREATE INDEX IF NOT EXISTS idx_auto_cache_created ON auto_cache(created_at)")
        con.commit()
def lookup_auto_cache(db_path: str,question: str) -> str | None:
    if not is_public_cache_eligible(question): return None
    with closing(sqlite3.connect(db_path,timeout=10)) as con:
        row=con.execute("SELECT reply FROM auto_cache WHERE normalized_key=?",(normalize_universal_question(question),)).fetchone()
    return str(row[0]) if row and row[0] else None
def save_auto_cache(db_path: str,question: str,reply: str) -> bool:
    if not is_public_cache_eligible(question) or not str(reply or "").strip(): return False
    key=normalize_universal_question(question)
    with closing(sqlite3.connect(db_path,timeout=10)) as con:
        con.execute("INSERT OR IGNORE INTO auto_cache VALUES(?,?,?,?)",(key,str(question).strip()[:500],str(reply).strip()[:12000],int(time.time())))
        con.execute("DELETE FROM auto_cache WHERE normalized_key IN (SELECT normalized_key FROM auto_cache ORDER BY created_at DESC LIMIT -1 OFFSET 5000)")
        con.commit()
        return con.execute("SELECT 1 FROM auto_cache WHERE normalized_key=?",(key,)).fetchone() is not None
