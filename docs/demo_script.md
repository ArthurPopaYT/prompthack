# 3-minute demo script (SignalBefore)

Open `http://127.0.0.1:8765` before you start (`uv run python radar.py serve`; use `--offline` on bad Wi-Fi).
Every number below is on screen; don't say any number that isn't.

| Clock | Screen | Say (aim for these words, not more) |
|---|---|---|
| **0:00–0:20** · Hook | **Live Story** tab, top of page | "Suppliers usually find a public tender the day it's published, when the spec is already written. We find it months earlier, from signals that are public today. We tested 18 such signals against a placebo. 3 survive. Here is the strongest one." |
| **0:20–1:20** · The story | Card **1 · Lead story** (VGR IVF) | "Västra Götalandsregionen closed its 150-million-kronor IVF procurement yesterday with no winner. TED says why: only one admissible tender. Historically, 21.6% of no-winner procedures are re-run by the same buyer within 9 months, against 4.5% for awarded ones. The median re-run comes 2.3 months later, around February." Click **TED 826881-2026** ↗ (2 s, come back). "Here is who to contact: the buyer unit, switchboard and review body, at organisation level. Named officers stay on TED; we don't copy them." |
| **1:20–1:55** · Proof | **Past Proof (hits + misses)** tab | "Is that real? These are dated cases: signal on date X, re-run on date Y, each one a link to TED. And we show misses too: about 4 in 5 no-winner procedures don't come back on TED. That's why we say 21.6, not 100." |
| **1:55–2:25** · Honesty | **Rules** tab, tier headings | "Two signals tell you *when* to call: no winner and insurance end dates. Three tell you *who* to watch. Eight we tested and rejected, including single-bid contracts. Our first engine said 7.35× for those; the placebo test says 0.99×, so we dropped it." |
| **2:25–2:50** · Scale + Maritime | Back to **Live Story**, scroll to the live list; then **Maritime demo** tab, memory panel | "Right now 1,208 Nordic procedures closed with no winner and haven't been re-run. At the historical rate, about 250 come back within 9 months." Switch tab. "Each supplier gets its own Maritime agent box that remembers what it has seen on its own disk: two sweeps, 16 notices remembered, nothing alerted twice." |
| **2:50–3:00** · Close | Stay on Maritime or go back to the story | "Public signals, tested against a placebo, linked to the source, with who to call. That's SignalBefore." |

## If something goes wrong

- **TED link slow:** don't wait; say "it opens the official notice" and move on.
- **Wi-Fi down:** the page works offline. The memory panel shows the saved snapshot (it says *Saved snapshot*), so say "saved from the agent at 16:13".
- **Asked about the 24/7 schedule:** "Sweeps run on demand today. The Maritime cron fires, but it doesn't deliver its prompt to the ZeroClaw template yet; we reported it to Maritime with the evidence."
- **Asked about the 4 pending engine rules:** "Not placebo-tested yet, so they're shown separately and we don't claim them."

## Timing marks to rehearse against

Hook ends **0:20** · Story ends **1:20** · Proof ends **1:55** · Rules end **2:25** · Maritime ends **2:50** · Close **3:00**.
If you're past **1:30** when leaving the story, cut the Maritime sentence down to "each supplier has its own agent with memory".
