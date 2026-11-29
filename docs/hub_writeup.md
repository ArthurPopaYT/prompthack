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
**SignalBefore** is an explicit, rule-based pre-tender intelligence engine, evidence viewer, supplier matcher, and Maritime agent system built on public data (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, Hankeikkuna, Gov GitHub). Zero black boxes: every rule, tier, hit, and miss links directly to dated TED notices.

### Creativity — Automated Discovery & Dual-Placebo Falsification (18 of 18 Tested)
Rather than pitching cherry-picked anecdotes, we built an **automated chronological holdout + dual-placebo harness** (`analysis/`, `scripts/validate_scorecard.py`) across **all 18 candidate signals** (17 rows) plus a **Cross-CPV Supply-Chain Cascade Miner (`PB-01`)**:
- **Kills false timing claims:** Single-bid expiry showed `8.4×` engine lift vs buyer baseline, but collapsed to **`0.99×`** under matched placebo end dates — so our harness **rejected it** (`8` rejected rows total).
- **Separates *When to Call* (`4` pass) from *Who to Watch*:**
  1. **No-winner tender (`BT-142 = clos-nw`, `Use`) + `BT-144` Stratification:** Re-runs **21.6%** in 9 months vs **4.5%** awarded (**`4.8×` lift**, **`2.3 mo`** median lead, `n = 4,761`, all 4 countries `18–28%` & both halves) — about **`25%` (`5.6–5.7×`)** when bids came in but none was accepted (`one-admis`, `tch-pr-error`, `rev-buyer`), and **`16.4%`** when nobody bid (`no-rece`).
  2. **PIN stated launch date (`pin-only` `BT-127`, `Use`):** **16.6%** (`731/4,396`) strict title-matched call in `[-7d, +30d]` of stated `BT-127` date vs `8.5%` at placebo dates, **`1.96×` lift** vs 30 country+year placebos (`2.0 mo` median warning; holds in all 4 countries (`1.90–2.16×`) & both halves (`2.09×` / `1.86×`); **`585` live upcoming PINs**).
  3. **Insurance end date (`CPV 66`, `Use`):** **21.3%** (`10/47`), **`2.75×` lift** vs 30 matched placebo shuffles (holds in all 4 halves).
  4. **Who to watch (6 signals, incl. statutory buyer reform: who will sign, examples only):** Matched within country + **buyer annual tender-volume quartile**, CORDIS grants (`10.2×` buyer lift vs `1.02×` timing), Cross-CPV cascades (`4.6×` vs `1.00×`), Gov GitHub (`2.5×` vs `0.99×`), Kohesio, and procurement hiring prove *which* buyers purchase without overclaiming exact month.
- **eForms XML Autopsy & GDPR Compliance:** Parses `1,226` TED XMLs (`188` shared mailboxes, **`0` personal emails**) for failure codes (`BT-142`/`BT-144`) and **organisation-level contacts only**, keeping named officers on TED.

### Proof — Dated `Date X → Date Y` Hits & Misses
Every rule links to dated TED records (`46` `0-bid -> re-run` comparables; `23` hits + `21` misses in the 8-stream corpus), placing misses directly beside hits (~78.4% of no-winner notices don't re-run on TED within 9 months).

### Interpretability & How a Supplier Wins (Viran Bonus)
- **"What Does Your Company Sell?" Matcher:** Maps plain English (164 product terms, 117 place terms) deterministically to CPVs across **`1,208` open no-winner procedures** (ranked by measured `BT-144` re-run rates `11%–33%`, `764` with values) **plus `585` upcoming `BT-127` planned tenders** (`1,793` live leads).
- **1-Click EU Art. 40 Brief & Offline Viewer:** Generates neutral Directive 2014/24/EU Art. 40 consultation briefs from TED XML facts + comparable re-runs; runs `--offline` with inline CSS and 12 s TED scan fallback.

### How We Used Maritime
We deployed **3 isolated Maritime Agent Boxes** (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running Runner v3 (`vm/agent_runner.py`, 10-page TED `ITERATION` cursors, tracking `310–698` notices/box on `/data/runs.jsonl` and `/data/briefings/`). After reloading ZeroClaw's OpenRouter config (`google/gemini-2.5-flash`), Maritime's `0 */6 * * *` cron woke all 3 sleeping boxes autonomously overnight (`00:00Z` and `06:00Z`, `"trigger": "cron"`), swept TED into `/data`, and returned to checkpoint sleep.

### Scope & Next Step
Built from public EU/TED sources (`2023–2026` required for 9-month forward windows); next step is running `analysis/doc_expiry.py` across Viran's full 80-country archive.
<!-- DESCRIPTION_END -->

---

## Maritime Challenge Note (paste on "My team" -> Maritime short note)

We deployed 3 isolated Maritime Agent Boxes (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running `vm/agent_runner.py` v3 (paginated TED v3 `ITERATION` cursors + notice-type filtering). Each box stores persistent run state, tracked TED notices (`310–698` per box), run diffs, and timestamped briefings on its `/data` volume (`runs.jsonl` and `/data/briefings/`), exposed in **Maritime demo -> Agent memory on /data** with live cloud reads and offline snapshot fallback. After diagnosing an earlier `12:00Z` ZeroClaw config-reload issue (reported via `POST /api/v1/feedback`) and restarting ZeroClaw with OpenRouter (`google/gemini-2.5-flash`), our `0 */6 * * *` cron triggers woke all 3 sleeping boxes autonomously overnight (`00:00Z` and `06:00Z`, `"trigger": "cron"`), swept TED into `/data`, and returned to checkpoint sleep.

---

## Architecture Diagram (for slides / screenshot)

```mermaid
flowchart LR
  S["Public Streams (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, GitHub)"] --> H["Automated Placebo & Holdout Harness (18 signals tested)"]
  H -->|"3 Use (when) · 6 Who to watch · 8 Rejected"| SC["outputs/scorecard.json"]
  S -->|"1,226 eForms XML parsed (0 personal emails)"| ND["outputs/notice_details.json"]
  SC --> V["Offline Single-File Viewer + 'What Do You Sell?' Matcher + Art. 40 Brief"]
  ND --> V
  S -->|"Live TED sweep + /data runs.jsonl"| M["3 Maritime Agent Boxes (Nordic Cloud, MedTech, Infra)"]
  M -->|"Briefings + diffs"| V
```

---

## 5 Captioned Screenshots to Upload on the Hub

1. **`Live Story` tab (Cover screenshot):** *Opening lead — Västra Götalandsregionen SEK 150M no-winner IVF tender with TED XML failure reason, organisation-level contact, and 4.8× placebo-tested lift.*
2. **`What does your company sell?` + `Art. 40 brief` modal:** *Deterministic supplier matcher filtering 1,208 open Nordic no-winner procedures into a custom pipeline and 1-click EU Art. 40 market-consultation brief.*
3. **`Past Proof (hits + misses)` tab:** *Dated historical Date X → Date Y TED proofs (including 4 verified BT-537 CPV 66 insurance contract-end hits) displayed alongside explicit misses.*
4. **`Rules` tab (Placebo Tiers):** *All 18 candidate signals tested and separated into Use (2), Who to watch (7, adjusted for buyer size), and Tested & rejected (8 rows — single-bid expiry killed at 0.99×).*
5. **`Maritime demo` tab (`Agent memory on /data`):** *Isolated Maritime Agent Boxes tracking TED notices across persistent `/data` sweeps with diffed briefings and live cloud/offline status.*

## Suggested Hub Links

- **Repo:** `https://github.com/ArthurPopaYT/prompthack`
- **Live Demo / Run locally:** `uv sync && uv run python radar.py serve` (opens `http://127.0.0.1:8765`, works `--offline`)
- **Video & Deck:** Upload `submission_media/SignalBefore_Demo.mp4` (69 s narrated 1080p walkthrough) and `submission_media/SignalBefore_Slides.pdf` before 15:00 EET.
