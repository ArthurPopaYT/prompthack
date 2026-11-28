# Hub Submission Copy — PromptHack 05 (`Team R2-D2`)

Ready to paste into `https://prompthack.aaltoes.com/hackathon-05/team/project`.
Verify character count before pasting (`Description` limit is **5,000 characters**).

---

## Project name

`SignalBefore`

## One-line pitch

Spot EU public purchases months before the tender drops using placebo-tested public signals, dated TED proofs, and compliant Article 40 briefs.

---

## Description (paste everything between the markers below — < 5,000 chars)

<!-- DESCRIPTION_START -->
### The Problem
Once a public tender is published on TED, the median time to contract start is 77 days and the specification is already written — often by whichever vendor spoke to the buyer months earlier, contributing to 1 in 4 EU contracts receiving a single bid. Viran's customers need to see purchases **before the tender exists**, know **why** a rule flagged them, and know **how to act legally**.

### What We Built
**SignalBefore** is an explicit, rule-based pre-tender intelligence engine, evidence viewer, supplier matcher, and Maritime agent system built during PromptHack 05 on public data (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, Hankeikkuna, Gov GitHub). No black boxes: every rule, tier, hit, and miss links directly to dated TED records.

### Creativity — Automated Discovery & Signal Falsification
Rather than pitching cherry-picked heuristics, we built an **automated chronological holdout + matched-placebo falsification harness** across **18 candidate signals** plus a **Cross-CPV Supply-Chain Cascade Miner (`PB-01`)** to discover and test procurement angles repeatably:
- **Kills false signals:** Single-bid expiry initially showed `7.35×` lift vs buyer baseline, but dropped to **`0.99×`** under matched placebo end dates — so our harness automatically **rejected it** (`Tested and rejected`, 8 rules total) instead of misleading users.
- **Unlocks 3 validated `Use` signals:**
  1. **No-winner tender (`BT-142 = clos-nw`):** Re-runs **21.6%** within 9 months vs **4.5%** for awarded procedures (**`4.8×` lift**, **`2.3 mo`** median lead, `n = 4,761` Nordic procedures; holds in all 4 countries `18–28%` and both halves `13.4% / 27.3%`).
  2. **Insurance end date (`CPV 66`):** **21.3%** (`10/47`) near-end call rate, **`2.75×` lift** over 30 matched placebo shuffles (holds in all 4 halves).
  3. **Reform creates/merges a buyer**, plus 2 **"Who to watch"** signals (Kohesio cohesion funding & procurement hiring).
- **eForms XML Failure Autopsy & Compliance:** Parses `1,226` TED XML notices (`188` shared mailboxes, **`0` personal emails**) for failure reasons (`BT-142`/`BT-144`) and **organisation-level contacts only**, keeping named officers on TED to respect Viran terms and GDPR.

### Proof — Real Dated Cases (`Date X → Date Y`), Hits & Misses
- **Dated TED Proofs:** Every rule links to `Date X → Date Y` TED records, including **46 dated `0-bid -> re-run` comparables** (14–274 days) and **23 hit + 21 miss cases** in the 8-playbook corpus (`27,317` TED notices, `1,751` out-of-time signals).
- **Honest Misses:** **Past Proof** places misses side-by-side with hits — showing ~78.4% of no-winner procedures do not re-appear in the local TED corpus within 9 months.

### Interpretability & How a Supplier Wins (Viran Bonus)
- **"What Does Your Company Sell?" Matcher:** Deterministically maps plain-English offers (164 product terms, 36 place terms) to CPV codes and countries across **`1,208` open Nordic no-winner procedures** (`764` with disclosed values) — zero LLM hallucination.
- **1-Click EU Art. 40 Brief:** Generates a copyable consultation brief grounded strictly in TED XML facts (failure reason, org contact, comparable re-runs, and neutral EU Directive 2014/24/EU Art. 40 questions).
- **Live TED Scanner & Offline Viewer:** Live `api.ted.europa.eu` queries (12 s limit), per-buyer cache, and a single self-contained HTML viewer (`--offline` ready).

### How We Used Maritime
We deployed **3 isolated Maritime Agent Boxes** (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) with Runner v2 (`vm/agent_runner.py`), persisting `runs.jsonl`, tracked procedure IDs, sweep diffs, and briefings on `/data` so nothing alerts twice. We also uncovered two platform cron-delivery bugs on ZeroClaw and filed a bug report via `POST /api/v1/feedback`; sweeps currently run reliably on demand in Maritime Cloud with offline viewer fallback.

### What's Next & Scope Note
Built during PromptHack 05 from public EU/TED sources with explicit corpus caveats shown in the UI. Next: extract stated contract-end clauses from Viran's document corpus (`analysis/doc_expiry.py`) and re-enable 6h autonomous wakes once Maritime patches cron prompt delivery.
<!-- DESCRIPTION_END -->

---

## Maritime Challenge Note (paste on "My team" -> Maritime short note)

We deployed 3 isolated Maritime Agent Boxes (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running `vm/agent_runner.py` v2 against `api.ted.europa.eu`. Each box stores persistent run state, tracked TED notices, run diffs, and timestamped briefings on its `/data` volume (`runs.jsonl` and `/data/briefings/`), exposed in the **Maritime demo -> Agent memory on /data** panel with live cloud reads (`radar.py maritime --memory`) and offline fallback. While verifying the 6-hour cron (`0 */6 * * *`), we identified a platform-side delivery issue where Maritime cron triggers failed to reach the ZeroClaw chat endpoint cleanly, submitted a reproducible bug report via `POST /api/v1/feedback`, and documented on-demand cloud sweeps transparently in the product.

---

## Architecture Diagram (for slides / screenshot)

```mermaid
flowchart LR
  S["Public Streams (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, GitHub)"] --> H["Automated Placebo & Holdout Harness (18 signals tested)"]
  H -->|"3 Use · 2 Who to Watch · 8 Rejected"| SC["outputs/scorecard.json"]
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
3. **`Past Proof (hits + misses)` tab:** *Dated historical Date X → Date Y TED proofs displayed alongside explicit misses so precision claims remain falsifiable.*
4. **`Rules` tab (Placebo Tiers):** *18 candidate signals separated into Use, Who to watch, and Tested & rejected — showing single-bid expiry killed after dropping from 7.35× to 0.99× under placebo.*
5. **`Maritime demo` tab (`Agent memory on /data`):** *Isolated Maritime Agent Boxes tracking TED notices across persistent `/data` sweeps with diffed briefings and live cloud/offline status.*

## Suggested Hub Links

- **Repo:** `https://github.com/ArthurPopaYT/prompthack`
- **Live Demo / Run locally:** `uv sync && uv run python radar.py serve` (opens `http://127.0.0.1:8765`, works `--offline`)
- **Video:** Record a clean 60-second Loom/OBS walkthrough following `docs/demo_script.md` and upload/link before 15:00 EET.
