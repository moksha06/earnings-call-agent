"""The earnings-brief agent. Same pattern as the KYC lab:
- LivePlanner: Claude reads the sources through tools and writes the brief (needs ANTHROPIC_API_KEY)
- DemoPlanner: scripted, no AI. Fills a fixed template from the same tools.
Both briefs then go through the fact-checker."""
import json, os, re, time
from . import tools, factcheck

SYSTEM = """You write one-page earnings briefs for an analyst who trades this stock's options around earnings.
Use the tools: read the press release and highlights, pull the SEC financials and the reaction history.
Then call submit_brief. Rules: every number must come from a tool result, written the way the source writes it
(rounding is fine). Separate what the company reported from your interpretation. No buy or sell advice:
describe how the stock has historically reacted, not what to do. Keep it to one page."""

def _fmt_b(x): return f"${x/1e9:.2f}B"

class DemoPlanner:
    name = "demo (scripted, no AI)"
    def run(self, ticker, filed, call):
        call("list_releases", ticker=ticker)
        h = call("extract_highlights", ticker=ticker, filed=filed)
        fin = call("get_financials", ticker=ticker)["quarters"]
        rx = call("reaction_history", ticker=ticker)
        call("read_transcript", ticker=ticker)
        # the quarter this release reports: the latest quarter ending before the filing date
        qs = [q for q in fin if q["quarter_end"] < filed]
        q, prev = qs[-1], qs[-2]
        nums = [{"label": "Revenue", "value": f"{_fmt_b(q['revenue'])}, up {q['revenue_yoy']*100:.0f}% year over year"},
                {"label": "Sequential growth", "value": f"{q['revenue_qoq']*100:.0f}% vs the prior quarter"}]
        if "operating_margin" in q: nums.append({"label": "GAAP operating margin", "value": f"{q['operating_margin']*100:.0f}%"})
        if "eps_diluted" in q: nums.append({"label": "GAAP diluted EPS", "value": f"${q['eps_diluted']:.2f}"})
        changed = []
        a, b = prev["revenue_yoy"] * 100, q["revenue_yoy"] * 100
        changed.append(f"Growth {'accelerated' if b > a else 'slowed'}: {a:.0f}% to {b:.0f}% year over year ({abs(b-a):.0f} pts).")
        if "operating_margin" in q and "operating_margin" in prev:
            m0, m1 = prev["operating_margin"] * 100, q["operating_margin"] * 100
            if round(m1) == round(m0): changed.append(f"GAAP operating margin held at {m1:.0f}%.")
            else: changed.append(f"GAAP operating margin {'widened' if m1 > m0 else 'narrowed'} from {m0:.0f}% to {m1:.0f}%.")
        if any(re.search(r"rais", g, re.I) for g in h["guidance"]): changed.append("Management raised guidance (see below).")
        past = [r for r in rx["reactions"] if r["filed"] < filed]
        this = next((r for r in rx["reactions"] if r["filed"] == filed), None)
        trade = (f"Across the {rx['n']} reports here, the stock moved {rx['avg_abs_move']*100:.1f}% on average the next day "
                 f"(either direction), and rose after {rx['up_count']} of {rx['n']}.")
        if this: trade += f" This report: {this['next_day_move']*100:+.1f}% the next day, {this['one_week_move']*100:+.1f}% over a week."
        watch = [f"Can year-over-year growth hold above {b:.0f}%?", "Delivery against the guidance above."]
        call("submit_brief", headline=h["title"] or h["highlights"][0], key_numbers=nums, guidance=h["guidance"][:4],
             what_changed=changed, how_it_trades=trade, watch_next=watch)

class LivePlanner:
    def __init__(self, model=None):
        import anthropic
        self.client = anthropic.Anthropic(); self.model = model or os.environ.get("EARNINGS_MODEL", "claude-sonnet-5-5")
        self.name = f"live ({self.model})"
    def run(self, ticker, filed, call):
        msgs = [{"role": "user", "content": f"Write the brief for {ticker}'s earnings release filed {filed}."}]
        for _ in range(15):
            r = self.client.messages.create(model=self.model, max_tokens=2000, system=SYSTEM, tools=tools.SCHEMAS, messages=msgs)
            call.usage(r.usage); msgs.append({"role": "assistant", "content": r.content})
            uses = [b for b in r.content if b.type == "tool_use"]
            if not uses: break
            res = [{"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(call(u.name, **u.input), default=str)[:14000]} for u in uses]
            msgs.append({"role": "user", "content": res})
            if any(u.name == "submit_brief" for u in uses): break

class Recorder:
    def __init__(self): self.trace, self.brief, self.tokens = [], None, {"input": 0, "output": 0}
    def __call__(self, _tool, **kw):
        if _tool == "submit_brief": self.brief = kw; self.trace.append({"tool": _tool}); return {"ok": True}
        try: out = tools.TOOLS[_tool](**kw)
        except Exception as e: out = {"error": str(e)}
        self.trace.append({"tool": _tool, "input": kw}); return out
    def usage(self, u): self.tokens["input"] += u.input_tokens; self.tokens["output"] += u.output_tokens

def _load_env(path=".env"):
    if os.path.exists(path):
        for line in open(path):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                if v and k not in os.environ: os.environ[k] = v

def planner():
    _load_env()
    return LivePlanner() if os.environ.get("ANTHROPIC_API_KEY") else DemoPlanner()

def brief_text(b):
    parts = [b.get("headline", "")] + [f"{n['label']}: {n['value']}" for n in b.get("key_numbers", [])]
    parts += b.get("guidance", []) + b.get("what_changed", []) + [b.get("how_it_trades", "")] + b.get("watch_next", [])
    return "\n".join(parts)

def run(ticker, filed, p=None):
    p = p or planner(); rec = Recorder(); t = time.time()
    p.run(ticker, filed, rec)
    b = rec.brief or {"headline": "Agent did not submit a brief", "key_numbers": []}
    rel = tools._release(ticker, filed)["text"]
    src = factcheck.source_values(rel, tools.get_financials(ticker, quarters=12)["quarters"], tools.reaction_history(ticker))
    fc = factcheck.check(brief_text(b), src)
    qs = [q for q in tools.get_financials(ticker, quarters=12)["quarters"] if q["quarter_end"] < filed]
    fc["labeled"] = factcheck.check_labels(b, qs[-1]) if qs else []
    return {"ticker": ticker, "filed": filed, "planner": p.name, "brief": b, "factcheck": fc, "trace": rec.trace,
            "source": tools._release(ticker, filed)["url"], "seconds": round(time.time() - t, 2), "tokens": rec.tokens}
