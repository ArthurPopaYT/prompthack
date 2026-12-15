# SignalBefore — Pre-Tender Intelligence Engine

Built for **PromptHack 05 — Viran Partner Challenge ("Win before the tender drops")** & **Maritime 24/7 Agent Challenge**.

SignalBefore is a deterministic EU public-procurement intelligence engine that surfaces pre-tender opportunities across 8 public-sector event streams (`PB-01`–`PB-08`).  
It parses TED eForms XML, validates every signal on chronological out-of-time cohorts against placebo baselines, and generates organisation-level Art. 40 market-dialogue briefs alongside 24/7 Maritime watchdog sweeps.  
**Tech Stack:** `Python` (`uv`) · `TED eForms XML / TED v3 API` · `Tailwind CSS` · `HTML/JS` · `Maritime Cloud Agents`

---

SignalBefore detects European public procurement windows early using explicit, traceable rules across 8 public-sector event streams (`PB-01` through `PB-08`). All displayed proof examples come from chronological out-of-time cohorts with a fully observed outcome window. A miss means no qualifying notice was found in this local corpus during that window; rule totals can overlap.

**Why it failed + who to contact.** For every TED-sourced lead (21 of 35), `radar.py enrich-contacts` reads the public TED eForms XML and shows the result status (BT-142) and the official non-award reason (BT-144, e.g. *"Only one admissible tender was received"*), the bid count, a supplier angle for the re-run, and the buyer's **organisation-level** contact: unit/department, city, switchboard, website, a shared mailbox when one is published (`registrator@`, `hankinnat@`, `upphandling…@`), and the review body. Named procurement officers and personal `first.last@` addresses are **never stored**; they stay behind the "Open TED notice" link. This follows Viran's dataset terms on officer contact details. The cache is `outputs/notice_details.json`, so the demo works offline; `scripts/verify_contacts.py` checks the no-personal-data rule.

**"What does your company sell?"** The bar at the top of the page maps a plain description to CPV divisions and countries using an explicit term list (`src/pipeline.py`; every chip shows the word that matched). It filters the 1,208 open no-winner procedures and the 35 watchlist leads to that scope as you type, and shows:
- the count
- the expected number of re-runs at the historical 21.6% rate
- the disclosed value per currency, as published and not converted

**Deploy Maritime watchdog for this profile** stores the profile on the best-matching existing agent box. It goes in `/data/profiles/<slug>/` with its own seen-set, run log and briefings, and runs the first TED sweep immediately. No new billed agent is created.

**Art. 40 brief.** Every no-winner notice, on lead cards or in the matcher results, has a **Generate Art. 40 brief** button. The copyable one-page brief has four parts:
1. Why it failed (TED BT-142/BT-144, bids, lots, procedure, the buyer's own scope text)
2. The organisation-level contact route and review body
3. Three neutral market-dialogue questions, chosen by explicit rules from those facts, with the Art. 41 equal-treatment note
4. A dated comparable: the same buyer re-running a 0-bid procedure in the same CPV division, preferring the same country. 46 such pairs exist in the corpus, giving 65% of open procedures a same-category comparable; the brief says so when none exists

All 1,208 open procedures are cached (`radar.py enrich-contacts --open-list`, about 10 minutes), so briefs work with `serve --offline`. Run `scripts/verify_pipeline.py` to check the data.

The corpus does not yet include Viran's gated starter dataset ([`viran-ai/win-before-the-tender-drops`](https://huggingface.co/datasets/viran-ai/win-before-the-tender-drops): 12,850 procedures, extracted text for 5,877 of them). Use it only after accepting its terms on Hugging Face. Treat every open lead as something to investigate, not as a certain future tender.

## Quick Start & Live Demo Commands

```powershell
# 1. Install Python dependencies and launch the offline-capable viewer + live TED scanner + Maritime demo
uv sync
uv run python radar.py serve

# 2. Before a stage demo: warm per-buyer scan caches and serve offline with zero TED network calls
uv run python radar.py warm-cache
uv run python radar.py serve --offline

# 3. Print backtest scorecard, dated X -> Y proofs & live 2027 watchlist
uv run python radar.py summary

# 4. Run a real-time TED API scan for ANY European buyer (12s time limit with saved-scan fallback)
uv run python radar.py scan "Turun kaupunki"
uv run python radar.py scan "Region Stockholm"

# 5. Inspect, sweep, or chat with the 3 persistent 24/7 Maritime supplier agents
uv run python radar.py maritime --status
uv run python radar.py maritime --sweep --agent watchdog-nordic-cloud
uv run python radar.py maritime --chat "Which Finnish buyers have open 2027 leads?" --agent watchdog-nordic-cloud

# 6. Re-run rule discovery, chronological backtesting & rebuild viewer/index.html
uv run python radar.py build

# 7. Failure reason + organisation-level buyer contact for every TED lead (cached in outputs/notice_details.json)
uv run python radar.py enrich-contacts
uv run python -m src.build_viewer
```

Open [http://127.0.0.1:8765/](http://127.0.0.1:8765/).

- **Offline rendering**: Tailwind CSS is pre-built and inlined into `viewer/index.html` from `src/viewer_assets/tailwind.css` (and rebuilt via `npm run build:css`), so the viewer works with no internet connection.
- **Resilient Live TED Scan**: Queries TED live with a 12 s time limit, saves successful scans under `outputs/scan_cache/`, and falls back to saved buyer scans in `outputs/scan_cache/` or dated demo snapshots in `outputs/demo_scan_cache.json` when TED is slow or offline.
- **Scorecard & evidence**: Headline numbers, rule tiers, and hits/misses come from `outputs/scorecard.json` (format: [`docs/scorecard_format.md`](docs/scorecard_format.md)), alongside per-rule holdout metrics and watchlist outputs generated by `uv run python radar.py build`.

## Maritime demo

**Persistent agent memory.** Each of the 3 supplier agents runs `vm/agent_runner.py` (v3, paginated TED v3 `ITERATION` cursors) on its own Maritime agent box. Every sweep polls the last 14 days of TED for the supplier's countries and CPV divisions, then writes to the box's persistent `/data` disk:

| File | What it holds |
|---|---|
| `/data/seen_signals.json` | Every notice the agent has matched. It is never alerted twice |
| `/data/runs.jsonl` | One line per sweep (time, trigger, counts, new notice IDs), append-only |
| `/data/briefings/<UTC>.md` | A briefing per sweep: what is new since the previous run, plus watch windows open now |

The Maritime tab's **Agent memory on /data** panel shows the run history, the diff between the last two runs and the latest briefing. **Read live from agent** wakes the box and runs `--memory` inside it; otherwise it shows the saved snapshot `outputs/maritime_memory.json`.

```powershell
uv run python radar.py maritime --sweep --agent watchdog-medtech-lab    # one on-demand sweep, appends run N+1
uv run python radar.py maritime --memory --agent watchdog-medtech-lab   # read /data memory live
uv run python radar.py maritime --snapshot                              # save all 3 for the offline viewer
uv run python radar.py maritime --upgrade-runner                        # re-install vm/agent_runner.py, keeps /data
```

**Schedule status (verified overnight autonomous cron):** Each agent has a `0 */6 * * *` Maritime cron trigger (`--sweep --trigger cron`). Earlier on 2026-11-28 (`12:00 UTC`), ZeroClaw dropped cron prompts before its OpenRouter config was reloaded (reported via `POST /api/v1/feedback`, ref `a1097746`). After configuring OpenRouter (`google/gemini-2.5-flash`) and restarting ZeroClaw on all 3 boxes, Maritime's `0 */6 * * *` schedule woke all 3 sleeping VMs autonomously at `18:00 UTC`, `00:00 UTC`, and `06:00 UTC` (`"trigger": "cron"` in `/data/runs.jsonl`), swept 2,500 TED notices per box into `/data`, and returned to checkpoint sleep.

Maritime remains on its own tab and outside the Viran evidence path. **Run local demo alert** filters saved leads through the selected Maritime supplier profile and displays one public TED signal without making a Maritime Cloud call; the 24/7 Maritime Cloud controls remain separate.

---

## Evidence: placebo and held-out backtests

[`analysis/`](analysis/README.md) puts 18 public signals through the same explicit tests: a placebo baseline, a held-out split and dated TED cases. Three pass (they predict when a tender is coming): **a procedure closed with no winner is re-run within 9 months 4.8x as often as an awarded one** (`21.6% vs 4.5%`, about `25%` when bids came in but none was accepted, `16%` when nobody bid), **PINs stating an explicit `BT-127` planned call date** (`1.96x` vs 30 country+year placebos across `4,396` PINs; holds in all 4 countries and both time halves), **insurance contract end dates** (`2.75x`). Reforms that create or merge a buyer tell you who will sign (2 reforms, examples only). `analysis/results/cancel_radar_now.csv` (`1,208` open no-winner procedures) and `analysis/results/pin_bt127_radar_now.csv` (`585` upcoming `BT-127` PINs) provide **1,793** live Nordic pre-tender opportunities.
