"""Public sources only: SEC EDGAR (8-K earnings press releases, XBRL financials) and Yahoo prices.
Transcripts are copyrighted, so they are never downloaded or committed. You can drop your own into
data/transcripts/<TICKER>.txt (git-ignored) for live mode."""
import html, json, os, re, subprocess, time
from datetime import datetime, timedelta

UA = os.environ.get("SEC_USER_AGENT", "earnings-call-agent research (set SEC_USER_AGENT to 'Your Name you@email.com')")
CIK = {"PLTR": "0001321655", "AVGO": "0001730168"}
CACHE = "data/raw"

def _get(url, path, ua=UA):
    os.makedirs(CACHE, exist_ok=True)
    if not os.path.exists(path) or time.time() - os.path.getmtime(path) > 86400:
        r = subprocess.run(["curl", "-s", "-L", "--http1.1", "--retry", "3", "-m", "60", "-A", ua, "-o", path, url])
        if r.returncode: raise RuntimeError("fetch failed: " + url)
        time.sleep(0.15)   # SEC fair-access: stay well under 10 requests a second
    return open(path, encoding="utf-8", errors="ignore").read()

def to_text(h: str) -> str:
    h = re.sub(r"(?is)<(script|style).*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"[ \t\xa0]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()

def earnings_releases(ticker, n=6):
    cik = CIK[ticker]
    sub = json.loads(_get(f"https://data.sec.gov/submissions/CIK{cik}.json", f"{CACHE}/sub_{ticker}.json"))
    r = sub["filings"]["recent"]; out = []
    for i, form in enumerate(r["form"]):
        if form == "8-K" and "2.02" in r["items"][i]:
            acc = r["accessionNumber"][i].replace("-", "")
            idx = json.loads(_get(f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/index.json", f"{CACHE}/idx_{acc}.json"))
            ex = [it["name"] for it in idx["directory"]["item"] if re.search(r"ex-?99", it["name"], re.I) and it["name"].endswith(".htm")]
            if not ex: continue
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc}/{ex[0]}"
            text = to_text(_get(url, f"{CACHE}/{acc}_{ex[0]}"))
            out.append({"ticker": ticker, "filed": r["filingDate"][i], "accession": r["accessionNumber"][i], "url": url, "text": text})
            if len(out) >= n: break
    return out

CONCEPTS = {"revenue": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"],
            "operating_income": ["OperatingIncomeLoss"], "net_income": ["NetIncomeLoss"],
            "eps_diluted": ["EarningsPerShareDiluted"]}

def quarterly_facts(ticker):
    """Quarterly values from XBRL company facts (10-Q quarters plus Q4 derived from the 10-K)."""
    cik = CIK[ticker]
    j = json.loads(_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", f"{CACHE}/facts_{ticker}.json"))
    g = j["facts"]["us-gaap"]; out = {}
    for key, names in CONCEPTS.items():
        q, annual = {}, {}
        for nm in names:
            if nm not in g: continue
            for unit, vals in g[nm]["units"].items():
                for v in vals:
                    if "frame" not in v: continue
                    days = (datetime.fromisoformat(v["end"]) - datetime.fromisoformat(v["start"])).days if "start" in v else 0
                    if 80 <= days <= 100: q.setdefault(v["end"], v["val"])
                    elif 350 <= days <= 380: annual.setdefault(v["end"], (v["start"], v["val"]))
        for end, (start, val) in annual.items():          # Q4 = full year minus the three reported quarters
            if end in q or key == "eps_diluted": continue
            inside = [x for e, x in q.items() if start < e < end]
            if len(inside) == 3: q[end] = val - sum(inside)
        out[key] = dict(sorted(q.items()))
    return out

def daily_prices(ticker):
    j = json.loads(_get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=5y&interval=1d", f"{CACHE}/px_{ticker}.json", ua="Mozilla/5.0"))
    r = j["chart"]["result"][0]
    return [(datetime.utcfromtimestamp(t).date().isoformat(), c) for t, c in zip(r["timestamp"], r["indicators"]["adjclose"][0]["adjclose"]) if c]

def reaction(prices, filed):
    """Both companies report after the close, so the reaction is filing-day close to next-day close."""
    days = [d for d, _ in prices]
    if filed not in days: return None
    i = days.index(filed)
    if i + 1 >= len(prices): return None
    return {"date": prices[i + 1][0], "move": prices[i + 1][1] / prices[i][1] - 1,
            "week": prices[min(i + 5, len(prices) - 1)][1] / prices[i][1] - 1}
