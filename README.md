# Earnings brief agent 🎙️

**Turns an earnings report into a one-page brief, and fact-checks every number it writes.** It reads the company's own press release from SEC filings, pulls the reported financials and past stock reactions, and writes: the numbers that matter, guidance in management's words, what changed since last quarter, and how the stock has traded after past reports.

![Earnings brief agent](output/earnings_briefs_preview.png)

> **Why I built this.** I trade PLTR and AVGO options around earnings, and on report night I want the signal fast: did growth speed up, did they raise guidance, and how big does this stock usually move? This writes that page for me, and shows its sources.

## Latest briefs (demo mode)

| | Palantir, reported 2026-11-02 | Broadcom, reported 2026-12-09 |
|---|---|---|
| Revenue | $2.31B, up 96% year over year | $35.44B, up 97% year over year |
| What changed | Growth accelerated: 93% to 96% year over year (3 pts). | Growth accelerated: 86% to 97% year over year (11 pts). |
| Typical next-day move (last 6 reports) | ±10.1%, up 3 of 6 | ±7.2%, up 3 of 6 |

One thing stands out: **great numbers don't mean the stock goes up.** Palantir raised guidance and grew revenue 96%, and the stock fell 1.6% the next day. In this window, both stocks rose after only 3 of 6 reports. That's why the brief shows reaction history next to the results.

## Fact-checking: how the brief earns trust

Across 12 briefs, **270 of 270 numbers** traced to a source, and **33 of 33 headline numbers** matched the reported figure for their label. There are two checks:

1. **Traceable.** Every number in the brief must appear in the press release or the SEC data, at the precision shown. An invented "$2.71B" or "69%" fails.
2. **Labeled correctly.** A number can exist in the sources and still be wrong, like putting the 96% growth rate where the operating margin belongs. So "Revenue", "operating margin" and "EPS" must equal *that quarter's* reported figure.

The tests plant both kinds of error and confirm they're caught. This matters most in live mode, where a model writes the brief: the checker verifies what it wrote, not what it says it did. That's the same lesson as my [KYC agent lab](https://github.com/moksha06/kyc-agent-lab).

**Limit:** check 1 can't tell which sentence a number belongs to. A real number used in the wrong place passes it, which is why check 2 exists for the headline figures.

## Demo mode and live mode

| | Demo mode (default) | Live mode |
|---|---|---|
| Who writes the brief | A scripted template filled from the same tools. **No AI.** | Claude, using the tools |
| Sources, fact-checker | Identical | Identical |
| Can read a call transcript | No | Yes, if you add your own (see below) |
| Needs | Nothing | An Anthropic API key in `.env` |

**Transcripts:** call transcripts are copyrighted, so none are downloaded or included here. In live mode you can paste your own copy into `data/transcripts/PLTR.txt` (git-ignored), and the agent will use it for what management emphasized on the call.

## How it works

```
earnings/sources.py    SEC EDGAR: earnings 8-Ks (Exhibit 99.1) and XBRL company facts; Yahoo daily closes
earnings/tools.py      list/read releases, extract highlights and guidance, financials with growth, reaction history, transcript
earnings/agent.py      DemoPlanner (template) and LivePlanner (Claude tool use); records the trace
earnings/factcheck.py  number parser, traceability check, label check
scripts/build.py       last 6 reports for each ticker -> output/briefs.json and output/earnings_briefs.html
```

## Run it

```bash
export SEC_USER_AGENT="Your Name you@email.com"   # the SEC asks automated users to identify themselves
python3 -m pytest -q tests
python3 scripts/build.py
cp .env.example .env     # optional: add your key for live mode
```

## Next

- Add the options market's implied move for the next report, next to the historical average
- Compare live-mode briefs with demo-mode ones: what does the model notice that the template misses?
- Alert me when a new 8-K lands, and write the brief within minutes

Learning project, not investment advice.
