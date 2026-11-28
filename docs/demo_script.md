# 3-minute demo script (SignalBefore)

Open `http://127.0.0.1:8765` before you start (`uv run python radar.py serve`; use `--offline` on bad Wi-Fi).
Live judging slots are **5–10 minutes** (1–2 min pitch, live demo, then Q&A). Keep the core walkthrough to **3:00** so you have plenty of time for judge questions. Every number below is on screen — don't say any number that isn't.

| Clock | Screen | Say (aim for these words, not more) |
|---|---|---|
| **0:00–0:20** · Hook | **Live Story** tab, top of page | "Suppliers usually find a public tender on TED the day it drops, with a median 77 days before contract start and specs already locked. We built **SignalBefore** to find the purchase months earlier from public signals — using an automated placebo-testing harness across 18 candidate signals. Only 3 earn a 'Use' verdict. Here is the strongest one." |
| **0:20–1:05** · The story & compliance | Card **1 · Lead story** (Västra Götalandsregionen IVF) | "Västra Götalandsregionen closed its 150-million-kronor IVF procurement yesterday with no winner. Our eForms parser extracts *why* it failed — only one admissible tender — plus who to contact at organisation level: buyer unit, shared mailbox, switchboard and review body. Named officers stay on TED; zero personal addresses are copied. Historically, 21.6% of no-winner procedures are re-run by the same buyer within 9 months, versus 4.5% for awarded ones — a 4.8× lift, coming back in a median 2.3 months." Click **TED 826881-2026** ↗ (2 s, come back). |
| **1:05–1:40** · Live Supplier Matcher + Art. 40 Brief *(Viran bonus)* | Top bar: **"What does your company sell?"** | Ask a judge for an industry, or click **`hospital imaging & lab equipment in the Nordics`**. "We match plain-English supplier descriptions deterministically to CPV codes and countries across 1,208 open Nordic no-winner procedures — 764 with disclosed value." Click **Art. 40 brief** on a result. "It generates an EU Article 40 market-dialogue brief from the TED XML facts, failed reason, shared buyer contact, and comparable historical re-runs." |
| **1:40–2:10** · Proof (hits + misses) | **Past Proof (hits + misses)** tab | "Every claim is backed by dated cases: signal on Date X, re-run on Date Y, linked to TED. And we put our misses right next to our hits — roughly 4 in 5 no-winner tenders don't come back on TED, which is why we report 21.6%, not 100." |
| **2:10–2:35** · Creativity & Honesty | **Rules** tab, tier headings | "Viran asked for ways to find angles automatically without black boxes. Our harness tests any candidate rule against matched placebos and held-out splits: 2 signals tell you *when* to call (no-winner re-runs and CPV 66 insurance end dates), 3 tell you *who* to watch, and 8 were tested and rejected — including single-bid contracts, which fell from 7.35× to 0.99× under placebo, so we killed them." |
| **2:35–2:55** · Maritime 24/7 Watchdog | **Maritime demo** tab → **Agent memory on /data** | "Suppliers shouldn't have to check a dashboard daily. Each vertical gets an isolated Maritime agent box (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) keeping sweep history and briefings on persistent `/data` disk so nothing is alerted twice." |
| **2:55–3:00** · Close | Stay on Maritime or return to **Live Story** | "Explicit rules, tested against placebos, linked to TED, with who to call under Article 40. That's SignalBefore." |

## If something goes wrong

- **TED link slow:** Don't wait — say *"it opens the official TED notice"* and move on.
- **Wi-Fi down:** Everything runs offline (`--offline` flag + pre-built inline CSS + `1,208` cached open procedure details + saved scan snapshots). Memory panel falls back to its saved snapshot cleanly.
- **Asked about the 24/7 schedule:** *"Sweeps run on demand today. The Maritime platform cron fires, but currently doesn't deliver its prompt to the ZeroClaw template; we sent Maritime a documented bug report via their feedback API."*
- **Asked about the 4 pending engine rules (`PB-01`..`PB-04`):** *"Shown separately and not promoted until they pass the same placebo check."*

## Pre-submission checklist (Sunday 15:00 EET hard deadline)

1. **Freeze code before 14:45 EET:** If a winning team edits code on their demo laptop after 15:00, rules state the team is disqualified. Push final commits before 14:45 and don't touch files after 15:00.
2. **Enter BOTH challenges on the Hub:** Click **"Enter this challenge"** on **Maritime** (on top of **Viran**) on `prompthack.aaltoes.com/hackathon-05`, and paste from [`docs/hub_writeup.md`](hub_writeup.md) before 15:00.
3. **Upload 5 captioned screenshots + 1-minute backup video** + **Mermaid / architecture diagram** on the Hub write-up page.

## Timing marks to rehearse against (`scripts/demo_timer.ps1`)

Hook **0:20** · Story **1:05** · Matcher & Art. 40 brief **1:40** · Proof **2:10** · Rules **2:35** · Maritime **2:55** · Close **3:00**.
If you're past **1:50** leaving the Matcher, shorten Proof & Maritime to one sentence each so you always finish cleanly before 3:00.
