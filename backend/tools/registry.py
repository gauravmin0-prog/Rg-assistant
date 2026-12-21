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


def _enabled(tool_id: str) -> bool:
    raw = os.getenv("RG_TOOL_" + tool_id.upper() + "_ENABLED", "true").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def list_tools() -> list[dict]:
    definitions = [
        ("datetime", "Current IST date/time and date arithmetic", "local", False),
        ("calculator", "Safe basic and scientific calculator", "local", False),
        ("wikipedia", "Free Wikipedia quick lookup with source links", "free-web", False),
    ]
    return [{"id": key, "name": name, "mode": mode, "enabled": _enabled(key),
             "requires_confirmation": confirm}
            for key, name, mode, confirm in definitions]


def _safe_math(expression: str):
    expr = str(expression or "").strip().replace("^", "**").replace("×", "*").replace("÷", "/")
    if not expr or len(expr) > MAX_EXPRESSION:
        raise ValueError("Expression is empty or too long")
    if not re.fullmatch(r"[0-9A-Za-z_+*/().,%\s-]+", expr):
        raise ValueError("Unsupported character in expression")
    expr = expr.replace("%", "/100")
    tree = ast.parse(expr, mode="eval")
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

    value = visit(tree)
    if isinstance(value, complex) or not math.isfinite(float(value)) or abs(value) > MAX_RESULT:
        raise ValueError("Invalid or oversized result")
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


def detect_tool_request(message: str) -> tuple[str, dict] | None:
    text = (message or "").strip()
    low = text.lower()
    if re.search(r"(आज.{0,12}(?:तारीख|date|दिन)|aaj.{0,12}date|आज\s*कौन.?सा\s*दिन|अभी\s*(कितने|क्या)\s*बजे|current\s*time|what\s+time\s+is\s+it|today.?s?\s+date|आज\s*का\s*दिन)", low):
        return "datetime", {"action":"now"}
    if re.search(r"(कल\s*(कौन.?सा\s*दिन|की\s*तारीख)|परसों\s*(कौन.?सा\s*दिन|की\s*तारीख))", low):
        offset = 2 if "परसों" in low else 1
        return "datetime", {"action":"add_days","days":offset}
    if re.search(r"(search\\s+(?:the\\s+)?web|विकिपीडिया|wikipedia|quick\\s+info|जानकारी\\s+खोज|सर्च\\s+करो)", low):
        query = re.sub(r"(?i)^.*?(?:विकिपीडिया|wikipedia)\\s*(?:पर|में)?\\s*", "", text).strip(" :?-")
        query = re.sub(r"(?i)\\s*(?:की\\s+जानकारी\\s+)?(?:खोजो|खोजिए|बताओ|बताइए|search|find)\\s*$", "", query).strip(" :?-")
        query = re.sub(r"(?i)^जानकारी\\s+(?:खोजो|खोजिए)\\s*", "", query).strip(" :?-")
        return ("wikipedia", {"query":query or text})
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
