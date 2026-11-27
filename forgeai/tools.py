"""Tool registry (4 tools) + the applicability gate the factory uses so it only attaches what a brief needs."""
import ast, operator, datetime, json, re, csv, urllib.request, urllib.parse
from .util import toks, stem, STOP

# ---------------- tool implementations: fn(args: dict, ctx: dict) -> str ----------------
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.USub: operator.neg, ast.Mod: operator.mod}


def _ev(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_ev(n.left), _ev(n.right))
    if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
        return _OPS[type(n.op)](_ev(n.operand))
    raise ValueError("unsupported expression")


def calculator(args, ctx):
    expr = str(args.get("expression", "")).replace(",", "").replace("%", "/100").replace("x", "*")
    try:
        return str(round(_ev(ast.parse(expr, mode="eval").body), 4))
    except Exception as e:
        return f"calculator error: {e}"


def current_date(args, ctx):
    return datetime.date.today().strftime("%A, %d %B %Y (%Y-%m-%d)")


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "forgeai/1.0"}), timeout=20) as r:
        return json.load(r)


def http_weather(args, ctx):
    city = str(args.get("city", "")).strip()
    try:
        g = _get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(city))
        loc = g["results"][0]
        w = _get(f"https://api.open-meteo.com/v1/forecast?latitude={loc['latitude']}&longitude={loc['longitude']}"
                 "&current=temperature_2m,wind_speed_10m,precipitation")["current"]
        return (f"{loc['name']}, {loc.get('country','')}: {w['temperature_2m']} C, wind {w['wind_speed_10m']} km/h, "
                f"precipitation {w['precipitation']} mm")
    except Exception as e:
        return f"weather lookup failed: {e}"


def csv_lookup(args, ctx):
    q = {stem(t) for t in toks(str(args.get("query", ""))) if t not in STOP}
    rows = []
    for path in ctx.get("csv_files", []):
        with open(path, newline="", encoding="utf-8", errors="ignore") as f:
            for row in csv.DictReader(f):
                line = " | ".join(f"{k}: {v}" for k, v in row.items())
                hit = len(q & {stem(t) for t in toks(line)})
                if hit:
                    rows.append((hit, line))
    rows.sort(key=lambda x: -x[0])
    return "\n".join(r[1] for r in rows[:5]) or "no matching rows"


REGISTRY = {
    "csv_lookup": {"fn": csv_lookup, "needs_csv": True,
                   "description": "Search the CSV catalogue/table in the knowledge folder for rows matching a query (part numbers, names, prices, stock).",
                   "args": '{"query": "<keywords>"}',
                   "trigger": r"catalog|lookup|look up|price|part|stock|spare|inventory|rate|record|table|list of|sku|lead time"},
    "calculator": {"fn": calculator, "needs_csv": False,
                   "description": "Evaluate an arithmetic expression exactly (totals, discounts, percentages, conversions).",
                   "args": '{"expression": "12 * 450 * 0.95"}',
                   "trigger": r"calculat|total|cost|sum|multipl|how much|quantity|convert|percent|%|discount|accru|pro-?rata|budget|estimate|compute"},
    "http_weather": {"fn": http_weather, "needs_csv": False,
                     "description": "Current weather for a city via the keyless open-meteo public API.",
                     "args": '{"city": "Rotterdam"}',
                     "trigger": r"weather|forecast|temperature|rain|wind|sea state|storm|climate"},
    "current_date": {"fn": current_date, "needs_csv": False,
                     "description": "Today's date (for deadlines, notice periods, delivery date estimates).",
                     "args": "{}",
                     "trigger": r"today|current date|deadline|due date|expir|how many days|days (left|until|remaining)|delivery date|eta\b|notice period|tomorrow|this week"},
}


def run_tool(name, args, ctx):
    return REGISTRY[name]["fn"](args if isinstance(args, dict) else {}, ctx)


def applicable(name, evidence_text, docs):
    """Deterministic gate: is there evidence in the BRIEF/REQUIREMENTS (not the docs) that this tool is needed?"""
    t = REGISTRY[name]
    if t["needs_csv"] and not any(d.kind == "csv" for d in docs):
        return False, "no CSV file in the document folder"
    if re.search(t["trigger"], evidence_text.lower()):
        return True, "brief/requirements mention a need this tool covers"
    return False, "nothing in the brief or requirements calls for this tool"


def registry_text():
    return "\n".join(f"- {n}: {t['description']}" for n, t in REGISTRY.items())
