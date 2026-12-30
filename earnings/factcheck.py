"""Every number in a brief must trace back to a source: the press release text or the SEC financials.
A number passes if some source value, rounded the way the brief shows it, equals it."""
import re

NUM = re.compile(r"(?P<neg>[-−])?\$?(?P<n>\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(?P<u>%|percent|pts?|percentage points?|billion|bn|B\b|million|M\b|thousand|K\b|x\b)?", re.I)
SCALE = {"billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "m": 1e6, "thousand": 1e3, "k": 1e3}

def parse(text):
    out = []
    for m in NUM.finditer(text):
        raw, u = m.group("n"), (m.group("u") or "").lower()
        v = float(raw.replace(",", "")); dec = len(raw.split(".")[1]) if "." in raw else 0
        if not u and 1990 <= v <= 2035 and dec == 0: continue           # a year
        if not u and v < 10 and dec == 0 and not m.group(0).startswith("$"): continue   # small counts like "Q3", "6 reports"
        kind = "pct" if u in ("%", "percent") else "pts" if u.startswith("p") else "abs"
        out.append({"text": m.group(0).strip(), "value": -v if m.group("neg") else v, "scale": SCALE.get(u, 1), "decimals": dec, "kind": kind})
    return out

def source_values(release_text, financials, reactions):
    vals = {"abs": set(), "pct": set()}
    for p in parse(release_text):
        if p["kind"] == "pct": vals["pct"].add(abs(p["value"]))
        else: vals["abs"].add(abs(p["value"]) * p["scale"])
    vals["pts"] = set()
    for key in ("revenue_yoy", "operating_margin"):
        series = [q[key] * 100 for q in financials if q.get(key) is not None]
        vals["pts"].update(abs(round(b) - round(a)) for a, b in zip(series, series[1:]))
        vals["pts"].update(abs(b - a) for a, b in zip(series, series[1:]))
    for q in financials:
        for k, v in q.items():
            if v is None or k == "quarter_end": continue
            if k in ("revenue_yoy", "revenue_qoq", "operating_margin"): vals["pct"].add(abs(v) * 100)
            else: vals["abs"].add(abs(v))
    for r in reactions.get("reactions", []):
        vals["pct"].update({abs(r["next_day_move"]) * 100, abs(r["one_week_move"]) * 100})
    if reactions.get("avg_abs_move"): vals["pct"].add(reactions["avg_abs_move"] * 100)
    vals["abs"].update({reactions.get("n", 0), reactions.get("up_count", 0)})
    return vals

def check(brief_text, src):
    results = []
    for p in parse(brief_text):
        target, d = abs(p["value"]), p["decimals"]
        if p["kind"] == "pts":   # a change in percentage points must be a quarter-to-quarter change in a reported ratio
            ok = any(round(s, d) == round(target, d) for s in src.get("pts", ()))
        elif p["kind"] == "pct":
            ok = any(round(s, d) == round(target, d) for s in src["pct"])
        else:
            ok = any(round(s / p["scale"], d) == round(target, d) for s in src["abs"])
        results.append({**p, "verified": ok})
    n = len(results)
    return {"numbers": n, "verified": sum(r["verified"] for r in results), "rate": (sum(r["verified"] for r in results) / n) if n else 1.0,
            "unverified": [r["text"] for r in results if not r["verified"]], "detail": results}

LABELS = {  # key-number label -> the reported field it must match, at the precision shown
    "revenue": ("revenue", 1e9), "operating margin": ("operating_margin", None), "eps": ("eps_diluted", 1)}

def check_labels(brief, quarter):
    """Stricter check for headline numbers: 'Revenue' must equal THIS quarter's reported revenue, etc."""
    out = []
    for n in brief.get("key_numbers", []):
        lab = n.get("label", "").lower()
        key = next((k for k in LABELS if k in lab and not re.search(r"guid|commercial|government|segment|u\.s\.", lab)), None)
        if not key or LABELS[key][0] not in quarter: continue
        field, scale = LABELS[key]; nums = parse(n.get("value", ""))
        if not nums: continue
        p = nums[0]; d = p["decimals"]
        actual = quarter[field] * 100 if field == "operating_margin" else quarter[field] / (p["scale"] if field == "revenue" else 1)
        out.append({"label": n["label"], "shown": p["text"], "reported": round(actual, d), "verified": round(actual, d) == round(abs(p["value"]), d)})
    return out
