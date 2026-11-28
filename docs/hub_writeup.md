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
Once a public tender is published on TED, the median time to contract start is 77 days and the specification is already written — often by whichever vendor spoke to the buyer months earlier, contributing to 1 in 4 EU contracts receiving a single bid. Viran's customers need to see purchases **before the tender exists**, know **why** a rule flagged them, and know **how to act legally**.

### What We Built
**SignalBefore** is an explicit, rule-based pre-tender intelligence engine, evidence viewer, supplier matcher, and Maritime agent system built during PromptHack 05 on public data (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, Hankeikkuna, Gov GitHub). No black boxes: every rule, tier, hit, and miss links directly to dated TED records.

### Creativity — Automated Discovery & Dual-Placebo Falsification (18 of 18 Tested)
Rather than pitching cherry-picked heuristics, we built an **automated chronological holdout + dual-placebo harness** (`analysis/`, `analysis/pending_placebo_test.py`, `scripts/validate_scorecard.py`) across **all 18 candidate signals** (17 rows; `Buyer size; advisor hired` grouped) plus a **Cross-CPV Supply-Chain Cascade Miner (`PB-01`)**:
- **Kills false timing signals:** Single-bid expiry initially showed `8.4×` engine lift vs buyer baseline, but collapsed to **`0.99×`** under matched placebo end dates — so our harness automatically **rejected it** (`Tested and rejected`, 8 rows total).
- **Separates *When to Call* from *Who to Watch*:**
  1. **No-winner tender (`BT-142 = clos-nw`, `Use`):** Re-runs **21.6%** within 9 months vs **4.5%** for awarded procedures (**`4.8×` lift**, **`2.3 mo`** median lead, `n = 4,761` Nordic procedures; holds in all 4 countries `18–28%` and both halves `13.4% / 27.3%`).
  2. **Insurance end date (`CPV 66`, `Use`):** **21.3%** (`10/47`) near-end call rate, **`2.75×` lift** over 30 matched placebo shuffles (holds in all 4 halves).
  3. **Statutory buyer reform (`Use (who)`) + 6 `Who to watch` signals (adjusted for buyer size):** Shuffling strictly within the **same country and buyer annual tender-volume quartile** (removing buyer-size bias), PINs (`20.6×` volume-matched buyer lift; `1.34×` timing lift), CORDIS EU grants (`10.2×` vs `1.02×`), Cross-CPV cascades (`4.6×` vs `1.00×`), Gov GitHub (`2.5×` vs `0.99×`), Kohesio EU funding, and procurement hiring prove *which* buyers purchase in that category/topic, without claiming inflated month-level timing precision.
- **eForms XML Failure Autopsy & Compliance:** Parses `1,226` TED XML notices (`188` shared mailboxes, **`0` personal emails**) for failure reasons (`BT-142`/`BT-144`) and **organisation-level contacts only**, keeping named officers on TED to respect Viran terms and GDPR.

### Proof — Real Dated Cases (`Date X → Date Y`), Hits & Misses
- **Dated TED Proofs:** Every rule links to `Date X → Date Y` TED records, including **46 dated `0-bid -> re-run` comparables** (14–274 days) and **23 hit + 21 miss cases** in the 8-playbook corpus (`27,317` TED notices, `1,751` out-of-time signals).
- **Honest Misses:** **Past Proof** places misses side-by-side with hits — showing ~78.4% of no-winner procedures do not re-appear in the local TED corpus within 9 months.

### Interpretability & How a Supplier Wins (Viran Bonus)
- **"What Does Your Company Sell?" Matcher:** Deterministically maps plain-English offers (164 product terms, 117 place terms) to CPV codes and countries across **`1,208` open Nordic no-winner procedures** (`764` with disclosed values) — zero LLM hallucination.
- **1-Click EU Art. 40 Brief:** Generates a copyable consultation brief grounded strictly in TED XML facts (failure reason, org contact, comparable re-runs, and neutral EU Directive 2014/24/EU Art. 40 questions).
- **Live TED Scanner & Offline Viewer:** Live `api.ted.europa.eu` queries (12 s limit), per-buyer cache, and a single self-contained HTML viewer (`--offline` ready).

### How We Used Maritime
We deployed **3 isolated Maritime Agent Boxes** (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running Runner v3 (`vm/agent_runner.py`, paginated TED `ITERATION` cursors + coverage tracking), persisting `runs.jsonl`, tracked procedure IDs, sweep diffs, and briefings on `/data` so nothing alerts twice. After reloading ZeroClaw's OpenRouter config (`google/gemini-2.5-flash`), Maritime's 6-hour cron (`0 */6 * * *`) woke sleeping boxes autonomously (`reason=autonomous` in 997 ms at `18:00:08Z`), ran `/data` sweeps, and checkpoint-slept cleanly.

### What's Next & Scope Note
Built during PromptHack 05 from public EU/TED sources with explicit corpus caveats and pooled-benchmark labels in the UI. Next: run multi-language contract-end extraction across Viran's full 80-country document corpus (`analysis/doc_expiry.py`).
<!-- DESCRIPTION_END -->

---

## Maritime Challenge Note (paste on "My team" -> Maritime short note)

We deployed 3 isolated Maritime Agent Boxes (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running `vm/agent_runner.py` v3 (paginated TED v3 `ITERATION` cursors + notice-type filtering). Each box stores persistent run state, tracked TED notices, run diffs, and timestamped briefings on its `/data` volume (`runs.jsonl` and `/data/briefings/`), exposed in **Maritime demo -> Agent memory on /data** with live cloud reads and offline snapshot fallback. After diagnosing an earlier `12:00Z` ZeroClaw config-reload issue (reported via `POST /api/v1/feedback`) and restarting ZeroClaw with OpenRouter (`google/gemini-2.5-flash`), our `0 */6 * * *` cron triggers woke sleeping boxes autonomously from checkpoint (`reason=autonomous` in ~1 s at `18:00:08Z`), swept TED into `/data`, and returned to checkpoint sleep.

---

## Architecture Diagram (for slides / screenshot)

```mermaid
flowchart LR
  S["Public Streams (TED v3 + eForms XML, CORDIS, JobTech, Kohesio, GitHub)"] --> H["Automated Placebo & Holdout Harness (18 signals tested)"]
  H -->|"2 Use (when) · 7 Who to watch · 8 Rejected"| SC["outputs/scorecard.json"]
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
