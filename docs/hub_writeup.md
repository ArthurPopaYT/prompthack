# Hub Submission Copy — PromptHack 05 (`Team R2-D2`)

Ready to paste into `https://prompthack.aaltoes.com/hackathon-05/team/project`.
Verify character count before pasting (`Description` limit is **5,000 characters**).

---

## Project name

`SignalBefore`

## One-line pitch

Spot public purchases months before the tender drops: placebo-tested public signals, dated TED proofs and Article 40 briefs.

---

## Description (paste everything between the markers below — < 5,000 chars)

<!-- DESCRIPTION_START -->
### The Problem
Once a public tender appears on TED, median time to contract start is 77 days and specs are already locked — contributing to 1 in 4 EU contracts receiving a single bid. Viran's customers need to spot purchases **before the tender exists**, verify **why** a rule fired, and engage **legally**.

### What We Built
**SignalBefore** is an explicit, rule-based pre-tender intelligence engine, evidence viewer, supplier matcher, and Maritime agent system built on public data (**137,000+ Nordic TED notices** + eForms XML, `Kolada`, `CORDIS`, `Kohesio`, `JobTech`, `Hankeikkuna`, `Gov GitHub`). Zero black boxes: every rule, tier, hit, and miss links directly to dated TED notices.

### Creativity — Automated Discovery & Dual-Placebo Falsification (18 of 18 Tested)
Rather than pitching anecdotes, we built an **automated chronological holdout + dual-placebo harness** (`analysis/`, `scripts/validate_scorecard.py`) across **all 18 signals** (`17` rows) plus a **Cross-CPV Supply-Chain Cascade Miner (`PB-01`)**:
- **Kills false timing claims:** Single-bid expiry showed `8.4×` engine lift vs buyer baseline, but collapsed to **`0.99×`** under matched placebo end dates — so our harness **rejected it** (`9` rejected signals across `8` rows).
- **Separates *When to Call* (`3` pass) from *Who to Watch* (`6` signals):**
  1. **No-winner tender (`BT-142 = clos-nw`, `Use`) + `BT-144` Stratification:** Re-runs **21.6%** in 9 months vs **4.5%** awarded (**`4.8×` lift**, **`2.3 mo`** median lead, `n = 4,761`, all 4 countries `18–28%` & both halves) — about **`25%` (`5.6–5.7×`)** when bids came in but none was accepted (`one-admis`, `tch-pr-error`, `rev-buyer`), and **`16.4%`** when nobody bid (`no-rece`).
  2. **PIN stated launch date (`pin-only` `BT-127`, `Use`):** **16.6%** (`731/4,396`) strict title-matched call in `[-7d, +30d]` of stated `BT-127` date vs `8.5%` at placebo dates, **`1.96×` lift** vs 30 country+year placebos (`2.0 mo` median warning; holds in all 4 countries `1.90–2.16×` & both halves `2.09×` / `1.86×`; **`585` live upcoming PINs**).
  3. **Insurance end date (`CPV 66`, `Use`):** **21.3%** (`10/47`), **`2.75×` lift** vs 30 matched placebo shuffles (holds in all 4 halves).
  - **Who to watch (`6` signals, incl. statutory buyer reform: who will sign, examples only):** Matched within country + **buyer annual tender-volume quartile**, CORDIS grants (`10.2×` buyer lift vs `1.02×` timing), Cross-CPV cascades (`4.6×` vs `1.00×`), Gov GitHub (`2.5×` vs `0.99×`), Kohesio, and procurement hiring prove *which* buyers purchase without overclaiming exact month.
- **eForms XML Autopsy & GDPR:** Parses `1,226` TED XMLs (`188` shared mailboxes, **`0` personal emails**) for failure codes (`BT-142`/`BT-144`) and **organisation-level contacts only**, keeping named officers on TED.

### Proof — Dated `Date X → Date Y` Hits & Misses
Every rule links to dated TED records (`46` `0-bid -> re-run` comparables; `23` hits + `21` misses in the 8-stream corpus), placing misses beside hits (~78.4% of no-winner notices don't re-run on TED within 9 months).

### Interpretability & How a Supplier Wins (Viran Bonus)
- **"What Does Your Company Sell?" Matcher:** Maps plain English (164 product terms, 117 place terms) deterministically to CPVs across **`1,208` open no-winner procedures** (ranked by measured `BT-144` re-run rates `11%–33%`, `764` with values) + **`585` upcoming `BT-127` planned tenders** + **`40` expiring insurance contracts** on `Live Story`.
- **1-Click EU Art. 40 Brief & Offline Viewer:** Drafts neutral Directive 2014/24/EU Art. 40 consultation briefs from TED XML facts + comparable re-runs; runs `--offline` with inline CSS and 12 s TED scan fallback.

### How We Used Maritime
We deployed **3 isolated Maritime Agent Boxes** (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running Runner v3 (`vm/agent_runner.py`, 10-page TED `ITERATION` cursors, tracking `310–698` notices/box on `/data/runs.jsonl` and `/data/briefings/`). After reloading ZeroClaw's OpenRouter config (`google/gemini-2.5-flash`), Maritime's `0 */6 * * *` cron woke all 3 sleeping boxes autonomously overnight (`00:00Z` and `06:00Z`, `"trigger": "cron"`), swept TED into `/data`, and returned to checkpoint sleep.

### How We Used AI
Built by pair-programming with **Claude Code**, **Cline/Cursor (Claude)**, and **Google Antigravity (Gemini)**: agents parsed 137k+ notices, falsified all 18 signals, hardened the offline viewer, and red-teamed PRs #1–#4, while we owned every product, privacy, and rule choice. Every prediction is deterministic code; `google/gemini-2.5-flash` runs only inside the 6h Maritime boxes grounded in `/data`.

### Scope & Next Step
Built from public EU/TED sources (`2023–2026` required for 9-month forward windows); next step is running `analysis/doc_expiry.py` across Viran's 80-country archive.
<!-- DESCRIPTION_END -->

---

## Maritime Challenge Note (paste on "My team" -> Maritime short note)

We deployed 3 isolated Maritime Agent Boxes (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running `vm/agent_runner.py` v3 (paginated TED v3 `ITERATION` cursors + notice-type filtering). Each box stores persistent run state, tracked TED notices (`310–698` per box), run diffs, and timestamped briefings on its `/data` volume (`runs.jsonl` and `/data/briefings/`), exposed in **Maritime demo -> Agent memory on /data** with live cloud reads and offline snapshot fallback. After diagnosing an earlier `12:00Z` ZeroClaw config-reload issue (reported via `POST /api/v1/feedback`) and restarting ZeroClaw with OpenRouter (`google/gemini-2.5-flash`), our `0 */6 * * *` cron triggers woke all 3 sleeping boxes autonomously overnight (`00:00Z` and `06:00Z`, `"trigger": "cron"`), swept TED into `/data`, and returned to checkpoint sleep.

---

## How We Used AI (paste where the Hub asks about AI use)

**Short version (fits in the Description if needed, ~390 chars):**
> We built SignalBefore by pair-programming with **Claude Code**, **Cline/Cursor (Claude)**, and **Google Antigravity (Gemini)**. We owned every problem, legal, privacy, and rule decision; the agents built and falsified the analysis, hardened the app, and red-teamed PRs #1–#4, while every prediction on screen comes from deterministic rules checked against real TED notices.

**Full version:**

We "vibe coded" SignalBefore across three complementary AI workflows — **Claude Code** on the `analysis/` corpus and PR audits, **Cline/Cursor (Claude)** on the core viewer/API/GDPR parser, and **Google Antigravity (Gemini)** on placebo extensions, Maritime Runner v3 + overnight cron recovery, cross-PR integration, and demo media — with an adversarial build-and-audit loop across PRs #1–#4. The product itself uses **no AI to make predictions**: rules, placebo tests, the supplier matcher, and the Art. 40 questions are explicit code, so every number on screen is reproducible from public data. The only model call at runtime is the optional chat/briefing synthesis inside the Maritime agents (OpenRouter `google/gemini-2.5-flash`, grounded only in each agent's own `/data`).

What we used the agents for, across our build-and-audit workflow:

1. **Corpus ingestion & self-falsifying analysis (Claude Code, `analysis/` + PRs #1, #3, #4).** Collected and parsed **137,000+ public TED notices** across FIN/SWE/DNK/NOR alongside `Kolada` municipal stats, `CORDIS` / `Kohesio` EU funding, and `JobTech` job ads. Turned every candidate signal into a strict `same buyer + same CPV + similar title` rule, ran 30-shuffle placebo and country/time-half holdouts to attack its own results, dropped rules that failed, and opened PR audits (#1, #3, #4) to fix mismatched numbers and plain-language limits (`3` pass timing, `6` *Who to watch*, `9` rejected across `8` rows).
2. **Repo audit & team split (Cline/Cursor + Claude).** Audited the codebase, caught that the first engine's naive single-bid expiry (`8.4×`) contradicted the placebo result (`0.99×`), and separated `src/` from `analysis/` behind one `outputs/scorecard.json` contract.
3. **Demo hardening & merge fixes (Cline/Cursor).** Inlined Tailwind CSS for `--offline` use, added a 12-second limit and saved-scan fallback to the live TED scan, wired the viewer to `scorecard.json` tiers and misses-beside-hits, and fixed the merge bug (`const lead`) that had blanked the page.
4. **"Why it failed" & GDPR-safe contacts from TED XML (Cline/Cursor).** Wrote `src/notice_details.py` (`BT-142` status, official `BT-144` non-award labels, bid counts) keeping **organisation-level contacts only** (`188` shared mailboxes, `0` personal emails across `1,226` notices, verified by `scripts/verify_contacts.py`) after we decided named officers must stay on TED.
5. **Supplier matcher & EU Art. 40 brief (Cline/Cursor + Antigravity).** Built the "What does your company sell?" bar (`164` product terms, `117` place terms) across `1,208` open no-winner procedures, `585` upcoming `BT-127` planned tenders, and `40` expiring insurance contracts, plus 1-click Art. 40 briefs with non-steering questions, the Art. 41 equal-treatment note, and comparable re-runs.
6. **Equal-volume placebos, `BT-144` / `BT-127` upgrades & clean Live Scan (Google Antigravity).** Built equal-volume buyer-quartile placebos (`analysis/pending_placebo_test.py` proving CORDIS `10.16×` and Cross-CPV `4.59×` identify *who* buys rather than *when*), integrated `BT-144` rates and `585` `BT-127` PINs into the matcher, and restricted `Live TED Scan` newest-first to the 3 proven `Use` rules with historical pairs.
7. **Maritime agent memory, Runner v3 & autonomous cron sweeps (Cline/Cursor + Google Antigravity).** Built append-only `/data` memory (`runs.jsonl`, diffed briefings, per-profile watchdogs on existing boxes) and upgraded to **Runner v3** (`vm/agent_runner.py`, 10-page TED `ITERATION` cursors tracking `310–698` notices/box). When the `12:00Z` cron failed to trigger, Cline diagnosed ZeroClaw's malformed permission/config behavior and filed a factual bug report (`POST /api/v1/feedback`); Antigravity later reloaded ZeroClaw's OpenRouter config (`google/gemini-2.5-flash`), confirmed `0 */6 * * *` cron woke all 3 sleeping boxes autonomously overnight (`00:00Z` and `06:00Z`, `"trigger": "cron"`), and synced the overnight snapshot.
8. **Verification, cross-PR integration & demo media (Cline/Cursor + Google Antigravity).** Built the 3-minute rehearsal script/timer (`docs/demo_script.md`, `scripts/demo_timer.ps1`), cross-merged PRs #1–#4 under `scripts/verify_all.py`, and scripted Playwright + FFmpeg pipelines to capture 5 Retina screenshots, build the 6-slide PDF, and render the `77 s` 1080p narrated demo video directly from the live app.

What stayed human:
- Choosing the problem and the strategy.
- Deciding to lead with placebo-tested numbers and show what failed.
- The privacy and Viran-terms decisions (organisation-level contacts only).
- Which features to build and in what order.
- Pushing, merging PRs #1–#4, and coordinating three agents across branches.
- Reviewing every metric, screenshot, and output.
- The pitch itself.

The agents asked before every decision that touched shared code, cost money, or affected compliance.

How we kept AI output honest:
- Every feature and signal was run against real TED data before it was committed.
- Check scripts guard the scorecard counts, cross-machine viewer hashes, and privacy rule (`validate_scorecard.py`, `verify_contacts.py`, `verify_pipeline.py`, `verify_all.py`).
- The app and README state limits openly — including rejected rules (`0.99×`), `21.6%` vs `78.4%` non-rerun base rates, the gated Viran archive, and the earlier `12:00Z` Maritime cron bug report before the overnight recovery.

---

## Architecture Diagram (for slides / screenshot)

```mermaid
flowchart LR
  S["Public Streams (137k+ TED + eForms XML, CORDIS, JobTech, Kohesio, Kolada, GitHub)"] --> H["Automated Placebo & Holdout Harness (18 signals tested)"]
  H -->|"3 Use (when) · 6 Who to watch · 9 Rejected (8 rows)"| SC["outputs/scorecard.json"]
  S -->|"1,226 eForms XML parsed (0 personal emails)"| ND["outputs/notice_details.json"]
  SC --> V["Offline Single-File Viewer + 'What Do You Sell?' Matcher + Art. 40 Brief"]
  ND --> V
  S -->|"Live TED sweep + /data runs.jsonl"| M["3 Maritime Agent Boxes (Nordic Cloud, MedTech, Infra)"]
  M -->|"Briefings + diffs"| V
```

---

## 5 Captioned Screenshots to Upload on the Hub

1. **`Live Story` tab (Cover screenshot):** *Opening lead — Västra Götalandsregionen SEK 150M no-winner IVF tender with TED XML failure reason, organisation-level contact, and 4.8× placebo-tested lift.*
2. **`What does your company sell?` + `Art. 40 brief` modal:** *Deterministic supplier matcher filtering 1,208 open Nordic no-winner procedures + 585 upcoming BT-127 PINs into a custom pipeline and 1-click EU Art. 40 market-consultation brief.*
3. **`Past Proof (hits + misses)` tab:** *Dated historical Date X → Date Y TED proofs (including 4 verified BT-537 CPV 66 insurance contract-end hits) displayed alongside explicit misses.*
4. **`Rules` tab (Placebo Tiers):** *All 18 candidate signals tested and separated into Use (3), Who to watch (6, adjusted for buyer volume quartile + reform examples), and Tested & rejected (9 signals across 8 rows — single-bid expiry killed at 0.99×).*
5. **`Maritime demo` tab (`Agent memory on /data`):** *Isolated Maritime Agent Boxes tracking TED notices across persistent `/data` sweeps with diffed briefings and live cloud/offline status.*

## Suggested Hub Links

- **Repo:** `https://github.com/ArthurPopaYT/prompthack`
- **Live Demo / Run locally:** `uv sync && uv run python radar.py serve` (opens `http://127.0.0.1:8765`, works `--offline`)
- **Video & Deck:** Upload `submission_media/SignalBefore_Demo.mp4` (77 s narrated 1080p walkthrough) and `submission_media/SignalBefore_Slides.pdf` before 15:00 EET.
