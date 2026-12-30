"""Run the agent on the last 6 earnings reports for PLTR and AVGO, fact-check each brief, build the page."""
import json, sys, time
sys.path.insert(0, ".")
from earnings.agent import run, planner
from earnings import tools

p = planner(); out = {"planner": p.name, "run_at": time.strftime("%Y-%m-%d %H:%M"), "tickers": {}}
for t in ("PLTR", "AVGO"):
    briefs = [run(t, r["filed"], p) for r in tools.list_releases(t)["releases"]]
    out["tickers"][t] = {"briefs": briefs, "financials": tools.get_financials(t, quarters=10)["quarters"], "reactions": tools.reaction_history(t)}
allb = [b for v in out["tickers"].values() for b in v["briefs"]]
out["summary"] = {"briefs": len(allb), "numbers": sum(b["factcheck"]["numbers"] for b in allb), "verified": sum(b["factcheck"]["verified"] for b in allb),
                  "labeled": sum(len(b["factcheck"]["labeled"]) for b in allb), "labeled_ok": sum(x["verified"] for b in allb for x in b["factcheck"]["labeled"]),
                  "tokens": {k: sum(b["tokens"][k] for b in allb) for k in ("input", "output")}}
json.dump(out, open("output/briefs.json", "w"), indent=1, default=str)
open("output/earnings_briefs.html", "w").write(open("web/template.html").read().replace("__DATA__", json.dumps(out, default=str)))
s = out["summary"]; print(f"[{p.name}] {s['briefs']} briefs; {s['verified']}/{s['numbers']} numbers traced; {s['labeled_ok']}/{s['labeled']} key numbers match their label")
