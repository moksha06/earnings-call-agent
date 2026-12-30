"""Tools for the earnings agent. Every tool returns its source, so each claim in a brief can be traced."""
import os, re, statistics
from functools import lru_cache
from . import sources

@lru_cache(maxsize=None)
def _releases(t): return sources.earnings_releases(t)
@lru_cache(maxsize=None)
def _facts(t): return sources.quarterly_facts(t)
@lru_cache(maxsize=None)
def _prices(t): return sources.daily_prices(t)

def _release(t, filed):
    for r in _releases(t):
        if r["filed"] == filed: return r
    raise ValueError(f"no release for {t} filed {filed}")

def list_releases(ticker):
    return {"ticker": ticker, "releases": [{"filed": r["filed"], "url": r["url"]} for r in _releases(ticker)]}

def read_release(ticker, filed, max_chars=12000):
    r = _release(ticker, filed)
    return {"source": r["url"], "text": r["text"][:max_chars], "truncated": len(r["text"]) > max_chars}

GUIDE = re.compile(r"(guidance|outlook|expects?|forecast|full[- ]year|fiscal year 20\d\d revenue|raising)", re.I)

def extract_highlights(ticker, filed):
    """Rule-based pass over the press release: headline bullets, guidance sentences, and the title."""
    r = _release(ticker, filed); lines = [l.strip(" |•\t") for l in r["text"].splitlines()]
    boiler = re.compile(r"(forward-looking|safe harbor|Nasdaq:|NYSE:|risks and uncertainties)", re.I)
    lines = [l for l in lines if not boiler.search(l) or len(l) < 120]
    title = next((l for l in lines if len(l) < 260 and re.search(r"(announces|reports).*(results|quarter|growth)", l, re.I)), "")
    bullets = [l for l in lines if 25 < len(l) < 400 and re.search(r"\d", l) and re.search(r"(revenue|income|eps|margin|cash|customer|rule of 40|guidance|dividend|growth|grew|up \d)", l, re.I)][:14]
    guidance = []
    for l in lines:
        for s in re.split(r"(?<=[.;])\s+", l.replace("U.S.", "U.S\u00a7")):
            s = s.replace("U.S\u00a7", "U.S.")
            if GUIDE.search(s) and re.search(r"\d", s) and 30 < len(s) < 300 and not boiler.search(s) and s not in guidance: guidance.append(s.strip())
    return {"source": r["url"], "title": title, "highlights": bullets[:10], "guidance": guidance[:8]}

def get_financials(ticker, quarters=8):
    f = _facts(ticker); rev = f["revenue"]; ends = list(rev)[-quarters - 4:]
    rows = []
    for i, e in enumerate(ends):
        row = {"quarter_end": e, "revenue": rev[e]}
        for k in ("operating_income", "net_income", "eps_diluted"):
            if e in f[k]: row[k] = f[k][e]
        yoy = ends[i - 4] if i >= 4 else None
        row["revenue_yoy"] = rev[e] / rev[yoy] - 1 if yoy else None
        row["revenue_qoq"] = rev[e] / rev[ends[i - 1]] - 1 if i else None
        if "operating_income" in row: row["operating_margin"] = row["operating_income"] / rev[e]
        rows.append(row)
    return {"source": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{sources.CIK[ticker]}.json", "quarters": rows[-quarters:]}

def reaction_history(ticker):
    px = _prices(ticker); out = []
    for r in _releases(ticker):
        x = sources.reaction(px, r["filed"])
        if x: out.append({"filed": r["filed"], "next_day_move": x["move"], "one_week_move": x["week"]})
    mv = [abs(x["next_day_move"]) for x in out]
    return {"source": "Yahoo Finance daily closes", "reactions": out,
            "avg_abs_move": statistics.mean(mv) if mv else None, "up_count": sum(x["next_day_move"] > 0 for x in out), "n": len(out)}

def read_transcript(ticker):
    p = f"data/transcripts/{ticker}.txt"
    if not os.path.exists(p): return {"available": False, "note": "No transcript provided. Add your own at " + p + " (git-ignored)."}
    return {"available": True, "source": p, "text": open(p).read()[:15000]}

TOOLS = {f.__name__: f for f in (list_releases, read_release, extract_highlights, get_financials, reaction_history, read_transcript)}

SCHEMAS = [
    {"name": "list_releases", "description": "List recent earnings press releases (SEC 8-K, Exhibit 99.1) for a ticker.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}},
    {"name": "read_release", "description": "Read the text of one earnings press release.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}, "filed": {"type": "string"}}, "required": ["ticker", "filed"]}},
    {"name": "extract_highlights", "description": "Headline bullets and guidance sentences from a release.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}, "filed": {"type": "string"}}, "required": ["ticker", "filed"]}},
    {"name": "get_financials", "description": "Quarterly revenue, operating income, net income and EPS from SEC XBRL data, with growth rates.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}},
    {"name": "reaction_history", "description": "Next-day and one-week stock moves after recent earnings reports.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}},
    {"name": "read_transcript", "description": "Read the user's own copy of the call transcript, if they provided one.", "input_schema": {"type": "object", "properties": {"ticker": {"type": "string"}}, "required": ["ticker"]}},
    {"name": "submit_brief", "description": "Submit the one-page brief. Every number must come from a tool result.", "input_schema": {"type": "object", "properties": {
        "headline": {"type": "string"}, "key_numbers": {"type": "array", "items": {"type": "object", "properties": {"label": {"type": "string"}, "value": {"type": "string"}}}},
        "guidance": {"type": "array", "items": {"type": "string"}}, "what_changed": {"type": "array", "items": {"type": "string"}},
        "how_it_trades": {"type": "string"}, "watch_next": {"type": "array", "items": {"type": "string"}}}, "required": ["headline", "key_numbers"]}},
]
