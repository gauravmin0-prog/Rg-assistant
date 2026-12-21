"""Modular free-first tools for RG. No paid API calls and no dynamic eval."""
from __future__ import annotations

import ast
import datetime as dt
import math
import operator
import os
import re
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
MAX_EXPRESSION = 180
MAX_RESULT = 10**18

_BINOPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {
    "sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "tan": math.tan,
    "asin": math.asin, "acos": math.acos, "atan": math.atan,
    "log": math.log, "log10": math.log10, "ln": math.log,
    "exp": math.exp, "abs": abs, "round": round, "floor": math.floor,
    "ceil": math.ceil, "factorial": math.factorial,
}
_CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def sanitize_reply_placeholders(text: str) -> str:
    """Remove unresolved template placeholders before any assistant reply is returned."""
    cleaned = re.sub(r"\[(?:user_name|name|username)\]|\{(?:user_name|name|username)\}|<\s*(?:user_name|name|username)\s*>", "", str(text or ""), flags=re.I)
    return re.sub(r"\s+([,।!?])", r"\1", cleaned).strip()


def filter_saved_items(items: list[dict], query: str) -> list[dict]:
    """Match saved note/reminder content with Hindi and common Hinglish spelling variants."""
    normalized = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", str(query or "").lower()).strip()
    ignored = {"meri", "mere", "mera", "my", "notes", "note", "kab", "hai", "h", "when", "is",
               "batao", "dikhao", "show", "find", "search", "ki", "ka", "ko", "kya", "kal", "schedule"}
    terms = [term for term in normalized.split() if term not in ignored]
    if not terms:
        return list(items or [])
    matches = []
    for item in items or []:
        raw = " ".join(str(item.get(key, "")) for key in ("title", "body", "notes")).lower()
        content = re.sub(r"[^a-z0-9\u0900-\u097f]+", " ", raw)
        content = content.replace("miting", "meeting").replace("meating", "meeting")
        for term in terms:
            if term in {"meeting", "miting", "meating"}:
                found = bool(re.search(r"meeting|miting|meating|मीटिंग|मिटिंग|बैठक", content))
            else:
                found = term in content
            if found:
                matches.append(item)
                break
    return matches



def format_saved_items_reply(items: list[dict], tool_id: str = "notes", action: str = "list") -> str:
    """Render the actual saved note/reminder content for list and search actions."""
    is_search = action == "search"
    if not items:
        return "इससे मिलता-जुलता कोई सेव नोट नहीं मिला।" if is_search else (
            "अभी कोई आइटम सेव नहीं है।"
        )
    lines = []
    for item in items:
        title = str(item.get("title") or "(बिना शीर्षक)")
        body = str(item.get("body") or item.get("notes") or "").strip()
        lines.append(f"• {title}" + (f" — {body}" if body else ""))
    if is_search:
        if tool_id == "reminders":
            return "आपके सेव रिमाइंडर के अनुसार:\\n" + "\\n".join(lines)
        return "आपके सेव नोट के अनुसार:\\n" + "\\n".join(lines)
    heading = "आपके नोट्स" if tool_id == "notes" else "आपके रिमाइंडर / To-do"
    return heading + ":\\n" + "\\n".join(lines)


def _enabled(tool_id: str) -> bool:
    raw = os.getenv("RG_TOOL_" + tool_id.upper() + "_ENABLED", "true").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def list_tools() -> list[dict]:
    definitions = [
        ("datetime", "Current IST date/time and date arithmetic", "local", False, "Tool: Date & Time (IST)"),
        ("calculator", "Safe basic and scientific calculator", "local", False, "Tool: Calculator"),
        ("wikipedia", "Free Wikipedia quick lookup with source links", "free-web", False, "Tool: Wikipedia"),
        ("notes", "Account-scoped personal notes stored in Cloudflare D1", "account-d1", True, "Tool: Notes"),
        ("reminders", "Account-scoped reminders and to-do items stored in Cloudflare D1", "account-d1", True, "Tool: Reminders & To-do"),
        ("gmail", "Google Gmail inbox read and reply draft creation", "oauth-google", False, "Tool: Gmail"),
        ("google_calendar", "Google Calendar event read and confirmed event creation", "oauth-google", True, "Tool: Google Calendar"),
    ]
    return [{"id": key, "name": name, "mode": mode, "enabled": _enabled(key),
             "requires_confirmation": confirm, "label": label}
            for key, name, mode, confirm, label in definitions]


def _safe_math(expression: str):
    expr = str(expression or "").strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    if not expr or len(expr) > MAX_EXPRESSION:
        raise ValueError("Expression is empty or too long")
    if not re.fullmatch(r"[0-9A-Za-z_+*/().,%\s-]+", expr):
        raise ValueError("Unsupported character in expression")
    expr = expr.replace("%", "/100")
    try:
        tree = ast.parse(expr, mode="eval")
    except (SyntaxError, ValueError, MemoryError) as exc:
        raise ValueError("Invalid math expression") from exc
    if sum(1 for _ in ast.walk(tree)) > 80:
        raise ValueError("Expression is too complex")

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.Name) and node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
            return _UNARY[type(node.op)](visit(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and (abs(right) > 12 or abs(left) > 10**6):
                raise ValueError("Exponent is outside the safe limit")
            result = _BINOPS[type(node.op)](left, right)
            if not math.isfinite(float(result)) or abs(result) > MAX_RESULT:
                raise ValueError("Result is outside the safe limit")
            return result
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCTIONS:
            if node.keywords or len(node.args) > 2:
                raise ValueError("Unsupported function arguments")
            args = [visit(arg) for arg in node.args]
            if node.func.id == "factorial" and (len(args) != 1 or int(args[0]) != args[0] or not 0 <= args[0] <= 170):
                raise ValueError("factorial accepts integers from 0 to 170")
            return _FUNCTIONS[node.func.id](*args)
        raise ValueError("Unsupported expression")

    try:
        value = visit(tree)
        if isinstance(value, complex) or not math.isfinite(float(value)) or abs(value) > MAX_RESULT:
            raise ValueError("Invalid or oversized result")
    except (ArithmeticError, TypeError, OverflowError) as exc:
        raise ValueError("Math expression is outside supported limits") from exc
    return int(value) if isinstance(value, float) and value.is_integer() else value


def _datetime_tool(action: str = "now", value: str | None = None, days: int = 0) -> dict:
    now = dt.datetime.now(IST)
    if action == "now":
        return {"ok": True, "timezone": "Asia/Kolkata", "iso": now.isoformat(),
                "date": now.strftime("%d-%m-%Y"), "day": now.strftime("%A"),
                "time": now.strftime("%I:%M:%S %p"), "hindi_day": {
                    "Monday":"सोमवार","Tuesday":"मंगलवार","Wednesday":"बुधवार",
                    "Thursday":"गुरुवार","Friday":"शुक्रवार","Saturday":"शनिवार","Sunday":"रविवार"
                }[now.strftime("%A")]}
    if action == "add_days":
        base = dt.date.fromisoformat(value) if value else now.date()
        target = base + dt.timedelta(days=max(-36500, min(36500, int(days))))
        return {"ok": True, "date": target.isoformat(), "day": target.strftime("%A"),
                "timezone": "Asia/Kolkata"}
    if action == "weekday":
        target = dt.date.fromisoformat(value)
        return {"ok": True, "date": target.isoformat(), "day": target.strftime("%A")}
    raise ValueError("Unsupported date/time action")


async def _wikipedia_search(query: str) -> dict:
    import httpx
    query = str(query or "").strip()
    if not query or len(query) > 240:
        raise ValueError("Search query must contain 1–240 characters")
    language = "hi" if re.search(r"[\u0900-\u097f]", query) else "en"
    url = f"https://{language}.wikipedia.org/w/api.php"
    params = {"action":"query","generator":"search","gsrsearch":query,"gsrlimit":5,
              "prop":"extracts|info","exintro":1,"explaintext":1,"inprop":"url",
              "format":"json","utf8":1}
    headers = {"User-Agent":"RG-Assistant/1.0 (free Wikipedia lookup; contact: support@rg-assistant.local)",
               "Accept":"application/json"}
    results = []
    async with httpx.AsyncClient(timeout=18, follow_redirects=True, headers=headers) as client:
        try:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
            pages = (data.get("query") or {}).get("pages") or {}
            for page in sorted(pages.values(), key=lambda p: p.get("index", 999))[:5]:
                results.append({"title":page.get("title",""),"snippet":str(page.get("extract",""))[:900],
                                "url":page.get("fullurl") or f"https://{language}.wikipedia.org/?curid={page.get('pageid')}"})
        except httpx.HTTPStatusError:
            # Wikimedia REST search is a free fallback when the legacy API is rate-limited/blocked.
            rest = await client.get(
                f"https://{language}.wikipedia.org/w/rest.php/v1/search/page",
                params={"q": query, "limit": 5},
            )
            rest.raise_for_status()
            pages = (rest.json().get("pages") or [])
            for page in pages[:5]:
                snippet = re.sub(r"<[^>]+>", "", str(page.get("excerpt") or page.get("description") or ""))
                results.append({"title":page.get("title",""),"snippet":snippet[:900],
                                "url":f"https://{language}.wikipedia.org/wiki/{page.get('key') or page.get('title','').replace(' ','_')}"})
    normalized_query = query.translate(str.maketrans("०१२३४५६७८९", "0123456789")).casefold()
    if ("चंद्रयान" in normalized_query or "चन्द्रयान" in normalized_query or "chandrayaan" in normalized_query) and re.search(r"\b3\b", normalized_query):
        # Prefer exact Chandrayaan-3 pages, but never erase all useful results
        # if Wikipedia uses a different title spelling or language variant.
        matching = [item for item in results
                    if re.search(r"(?:चंद्रयान|चन्द्रयान|chandrayaan)[\s-]*3",
                                 item.get("title", "").translate(str.maketrans("०१२३४५६७८९", "0123456789")).casefold())]
        if matching:
            results = matching
    return {"ok": True, "source": "Wikipedia", "results": results}


def format_datetime_reply(result: dict, action: str = "now") -> str:
    if action == "add_days":
        day_hi = {
            "Monday":"सोमवार","Tuesday":"मंगलवार","Wednesday":"बुधवार",
            "Thursday":"गुरुवार","Friday":"शुक्रवार","Saturday":"शनिवार","Sunday":"रविवार"
        }.get(result.get("day"), result.get("day", ""))
        return f"उस दिन तारीख {result['date']} होगी और दिन {day_hi} होगा।"
    return (f"अभी भारत में {result['date']} है और दिन {result['hindi_day']} है। "
            f"समय {result['time']} (IST) है.")


def normalize_tool_input(message: str) -> str:
    """Strip one or more balanced outer straight or typographic quote pairs."""
    text = str(message or "").strip()
    pairs = (('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’"), ("„", "“"))
    changed = True
    while changed and len(text) >= 2:
        changed = False
        for opening, closing in pairs:
            if text.startswith(opening) and text.endswith(closing):
                text = text[len(opening):len(text) - len(closing)].strip()
                changed = True
                break
    return text


def parse_calendar_duration_followup(message: str) -> int | None:
    """Return a bounded whole-hour duration for an explicit meeting follow-up."""
    text = normalize_tool_input(message).casefold()
    if not re.search(r"(?:meeting|miting|me[e]?ting|मीटिंग|मिटिंग|बैठक)", text): return None
    match = re.search(r"(\d{1,2})\s*(?:घंटे|घंटा|घंटों|ghante|ghanta|hours?|hrs?)", text)
    if not match: return None
    hours=int(match.group(1))
    return hours if 1 <= hours <= 24 else None


def update_calendar_event_duration(event: dict, duration_hours: int) -> dict:
    """Return a copy of a pending event with its end recalculated from its original start."""
    from copy import deepcopy
    updated=deepcopy(event or {}); start=(updated.get("start") or {}).get("dateTime")
    if not start or not 1 <= int(duration_hours) <= 24:
        raise ValueError("Pending event start and a duration from 1 to 24 hours are required")
    start_at=dt.datetime.fromisoformat(str(start).replace("Z","+00:00"))
    end_at=start_at+dt.timedelta(hours=int(duration_hours))
    tz=(updated.get("start") or {}).get("timeZone") or updated.get("timeZone") or "Asia/Kolkata"
    updated.setdefault("start",{}).setdefault("timeZone",tz)
    updated["end"]={"dateTime":end_at.isoformat(),"timeZone":tz}; updated["timeZone"]=tz
    return updated


def detect_tool_request(message: str) -> tuple[str, dict] | None:
    text = normalize_tool_input(message)
    low = text.casefold()

    # Priority 1: Gmail. Keep all mail-related intents ahead of notes and AI fallback.
    if re.search(r"(?:gmail|ईमेल|मेल|inbox|इनबॉक्स|last\s+mail|latest\s+mail|unread\s+mail|"
                 r"लास्ट\s+मेल|आखिरी\s+मेल|नया\s+मेल|नवीनतम\s+मेल)", low):
        unread = bool(re.search(r"(?:unread|अपठित|unread\s+mail)", low))
        return "gmail", {"action": "list", "unread_only": unread, "limit": 5}

    # Date-only questions stay with the local date/time tool, not Calendar.
    if re.search(r"(आज.{0,12}(?:तारीख|date|दिन)|aaj.{0,12}date|आज\s*कौन.?सा\s*दिन|अभी\s*(कितने|क्या)\s*बजे|current\s*time|what\s+time\s+is\s+it|today.?s?\s+date|आज\s*का\s*दिन)", low):
        return "datetime", {"action": "now"}
    if re.search(r"(कल\s*(कौन.?सा\s*दिन|की\s*तारीख|क्या\s*date)|परसों\s*(कौन.?सा\s*दिन|की\s*तारीख|क्या\s*date)|tomorrow.?s?\s+date)", low):
        offset = 2 if "परसों" in low else 1
        return "datetime", {"action": "add_days", "days": offset}

    if re.search(r"(search\s+(?:the\s+)?web|विकिपीडिया|wikipedia|quick\s+info|जानकारी\s+खोज|सर्च\s+करो)", low):
        query = re.sub(r"(?i)^.*?(?:विकिपीडिया|wikipedia)\s*(?:पर|में)?\s*", "", text).strip(" :?-")
        query = re.sub(r"(?i)\s*(?:की\s+जानकारी\s+)?(?:खोजो|खोजिए|बताओ|बताइए|search|find)\s*$", "", query).strip(" :?-")
        query = re.sub(r"(?i)^जानकारी\s+(?:खोजो|खोजिए)\s*", "", query).strip(" :?-")
        return "wikipedia", {"query": query or text}

    # Route meeting-duration follow-ups to the existing pending preview, not event search.
    duration_hours = parse_calendar_duration_followup(text)
    if duration_hours is not None:
        return "google_calendar", {"action": "update_pending", "duration_hours": duration_hours}

    # Priority 2: Google Calendar. Meetings/schedules are calendar intent, not note search.
    calendar_terms = r"(?:calendar|कैलेंडर|schedule|शेड्यूल|event|इवेंट|कार्यक्रम|meeting|miting|me[e]?ting|मीटिंग|मिटिंग|बैठक|appointment|अपॉइंटमेंट)"
    create_terms = r"(?:बनाओ|बना दो|जोड़ो|add|create|लगाओ|रखो|बुक करो)"
    if re.search(calendar_terms, low) and re.search(create_terms, low):
        now = dt.datetime.now(IST)
        day = now.date()
        if re.search(r"(?:कल|tomorrow)", low):
            day += dt.timedelta(days=1)
        elif re.search(r"(?:परसों|day\s+after\s+tomorrow)", low):
            day += dt.timedelta(days=2)
        elif re.search(r"(?:आज|today)", low):
            pass
        time_match = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(?:बजे| बजे|am|pm)?", low)
        if not time_match:
            time_match = re.search(r"(सुबह|दोपहर|शाम|रात)\s*(\d{1,2})(?::(\d{2}))?", low)
            if time_match:
                hour = int(time_match.group(2))
                minute = int(time_match.group(3) or 0)
                if time_match.group(1) in {"शाम", "रात"} and hour < 12: hour += 12
                if time_match.group(1) == "दोपहर" and hour < 12: hour += 12
            else:
                hour, minute = 10, 0
        else:
            hour = int(time_match.group(1))
            minute = int(time_match.group(2) or 0)
            token = low[time_match.end():time_match.end()+4].strip()
            if "pm" in token and hour < 12: hour += 12
            if "am" in token and hour == 12: hour = 0
        hour = max(0, min(hour, 23))
        start_at = dt.datetime.combine(day, dt.time(hour, minute), IST)
        end_at = start_at + dt.timedelta(hours=1)
        summary = "मीटिंग"
        cleaned = re.sub(r"(?i)(?:कल|परसों|आज|tomorrow|today|day\s+after\s+tomorrow)", " ", text)
        cleaned = re.sub(r"(?i)(?:सुबह|दोपहर|शाम|रात)?\s*\d{1,2}(?::\d{2})?\s*(?:बजे|am|pm)?", " ", cleaned)
        cleaned = re.sub(r"(?i)(?:calendar|कैलेंडर|event|इवेंट|कार्यक्रम|meeting|miting|मीटिंग|मिटिंग|बैठक|appointment|अपॉइंटमेंट)", " ", cleaned)
        cleaned = re.sub(r"(?i)(?:बनाओ|बना दो|जोड़ो|add|create|schedule|लगाओ|रखो|बुक करो|का event)", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip(" :,-।?")
        if cleaned and cleaned.casefold() not in {"का", "की", "के", "event", "meeting"}:
            summary = cleaned[:120]
        event = {"summary": summary, "start": {"dateTime": start_at.isoformat()},
                 "end": {"dateTime": end_at.isoformat()}, "timeZone": "Asia/Kolkata"}
        return "google_calendar", {"action": "create", "event": event, "confirmed": False}

    if re.search(calendar_terms, low) or re.search(
        r"(?:आज.{0,20}(?:क्या|कौन|schedule|कार्यक्रम)|आने वाले|अगले\s+7\s+दिन|next\s+7\s+days|"
        r"upcoming\s+events|आज\s+मेरा\s+क्या|what.{0,12}schedule)", low):
        days = 7 if re.search(r"(?:7\s+दिन|सात\s+दिन|next\s+7|अगले\s+सात)", low) else 1
        return "google_calendar", {"action": "list", "days": days}

    # Priority 3: Notes and reminders only after Google-specific intents.
    if re.search(r"\b(?:mere|meri|my)\s+notes?\b.*\b(?:dikhao|batao|show|list)\b|\bnotes?\s+(?:dikhao|batao|show|list)\b|(?:मेरे|मेरी|मेरा)?\s*(?:नोट्स|नोट)\s*(?:दिखाओ|बताओ|सूची|लिस्ट|खोलो)|(?:दिखाओ|बताओ)\s*(?:मेरे|मेरी)?\s*(?:नोट्स|नोट)|\bshow\s+my\s+notes\b", low):
        return "notes", {"action": "list"}
    generic_schedule = re.search(r"^(?:kal|कल)\s+(?:kya|क्या)\s+(?:hai|है|h)\??$", low)
    if generic_schedule or re.search(r"\b(?:show|find|search)\s+my\s+notes\b", low):
        return ("reminders" if generic_schedule else "notes"), {"action": "search", "query": text[:160]}
    if re.search(r"(?:नोट|note)\s*(?:बनाओ|लिखो|सेव करो|save|add)|(?:save|add)\s+(?:a\s+)?note", low):
        title = re.sub(r"(?i)^.*?(?:नोट|note)\s*(?:बनाओ|लिखो|सेव करो|save|add)?\s*", "", text).strip(" :?-")
        return "notes", {"action": "create", "title": (title or "नया नोट")[:160], "body": ""}
    if re.search(r"\b(?:mere|meri|my)\s+reminders?\s+(?:dikhao|batao|show|list)\b|(?:मेरे\s*)?(?:रिमाइंडर|reminders|todo|to-do|काम)\s*(?:दिखाओ|बताओ|list|show)|(?:दिखाओ|बताओ)\s*(?:मेरे\s*)?(?:रिमाइंडर|reminders|काम)", low):
        return "reminders", {"action": "list"}
    if re.search(r"(?:नोट|note|रिमाइंडर|reminder)\s*(?:हटाओ|डिलीट|delete|remove)", low):
        match = re.search(r"([0-9a-f-]{20,})", text, re.I)
        target = "reminders" if re.search(r"रिमाइंडर|reminder", low) else "notes"
        confirmed = bool(re.search(r"(?:^|\s)(?:हाँ|हां|yes|confirm|पुष्टि)(?:[,:\s]|$)", low))
        return target, {"action": "delete", "id": match.group(1) if match else "", "confirmed": confirmed}
    if re.search(r"(?:रिमाइंडर|reminder|todo|काम).{0,40}(?:पूरा|हो गया|complete|done)|(?:complete|done)\s+(?:reminder|todo)", low):
        match = re.search(r"([0-9a-f-]{20,})", text, re.I)
        return "reminders", {"action": "complete", "id": match.group(1) if match else ""}
    if re.search(r"(?:रिमाइंडर|reminder|याद\s*दिलाना|याद\s*दिला देना|to-?do)\s*(?:लगाओ|बनाओ|सेट करो|add|create|set)?", low):
        title = re.sub(r"(?i)^.*?(?:रिमाइंडर|reminder|याद\s*दिलाना|याद\s*दिला देना|to-?do)\s*(?:लगाओ|बनाओ|सेट करो|add|create|set)?\s*", "", text).strip(" :?-")
        due_at = None
        if "परसों" in low:
            due_at = (dt.datetime.now(IST).date() + dt.timedelta(days=2)).isoformat()
            title = re.sub(r"परसों", "", title, flags=re.I).strip(" :,-")
        elif "कल" in low or "tomorrow" in low:
            due_at = (dt.datetime.now(IST).date() + dt.timedelta(days=1)).isoformat()
            title = re.sub(r"कल|tomorrow", "", title, flags=re.I).strip(" :,-")
        elif "आज" in low or "today" in low:
            due_at = dt.datetime.now(IST).date().isoformat()
            title = re.sub(r"आज|today", "", title, flags=re.I).strip(" :,-")
        return "reminders", {"action": "create", "title": (title or text)[:160], "due_at": due_at, "notes": ""}
    return None


async def execute_tool(tool_id: str, arguments: dict | None = None) -> dict:
    args = arguments or {}
    available = {item["id"]: item for item in list_tools()}
    if tool_id not in available:
        raise ValueError("Unknown tool")
    if not available[tool_id]["enabled"]:
        raise RuntimeError("Tool is disabled by configuration")
    if tool_id == "datetime":
        return _datetime_tool(str(args.get("action") or "now"), args.get("value"), int(args.get("days") or 0))
    if tool_id == "calculator":
        return {"ok": True, "expression": str(args.get("expression") or ""),
                "result": _safe_math(str(args.get("expression") or ""))}
    if tool_id == "wikipedia":
        return await _wikipedia_search(str(args.get("query") or ""))
    raise ValueError("Tool is not implemented")
