# SignalBefore — Pre-Tender Intelligence Engine

Built for **PromptHack 05 — Viran Partner Challenge ("Win before the tender drops")** & **Maritime 24/7 Agent Challenge**.

**SignalBefore** detects European public purchases **2 to 10 months before tender publication** using explicit, traceable rules across **8 public-sector event streams**:

1. **`PB-03` — EU Research & Infrastructure Grants (`CORDIS → TED`)**: Signed EU Horizon grants at universities, hospitals, and cities preceding lab instrument, drone, medical device, and compute tenders.
2. **`PB-05` — Uncontested Single-Bid Contract Expiry (`1-Bid Award → Contestable Renewal`)**: Expiring contracts won with only 1 bid, giving challengers a 6–9 month EU Art. 40 market-consultation window.
3. **`PB-08` — Zero-Bid Failed Tender Re-Drop (`0-Bid Result → Revised Tender`)**: Unfilled tenders that closed with 0 bids, flagging urgent spec-revision outreach with zero incumbent.
4. **`PB-07` — Pre-Market Consultations & Ministry Mandates (`TED PIN / Hankeikkuna → Agency TED`)**: Prior Information Notices (`pin-only`, `pin-rtl`) and Finnish government reform mandates (`api.hankeikkuna.fi`) preceding agency tenders.
5. **`PB-06` — Public-Sector Hiring Precursor (`Platsbanken / JobTech → TED`)**: Technical, system-architect, and project-lead job ads at public agencies preceding aligned procurements.
6. **`PB-02` — Mid-Contract Distress & Bridge Notices (`can-modif` / `veat` → Re-Tender)**: EU Art. 72 contract modifications and sole-source VEAT bridge notices preceding competitive replacements.
7. **`PB-01` — Automated Cross-CPV Supply-Chain Cascade Miner (`Upstream CPV_A → Downstream CPV_B`)**: Statistically high-lift category cascades learned on historical training splits.
8. **`PB-04` — Public-Sector GitHub Sandboxes (`Gov GitHub → IT & Cloud Tender`)**: Open-source repositories created by European digital agencies preceding external IT tenders.

---

## Quick Start & Live Demo Commands

```powershell
# 1. Launch the minimalist evidence viewer + live TED API scanner + 24/7 Maritime Watchdog
uv run python radar.py serve

# 2. Print backtest scorecard, dated X -> Y proofs & live 2027 watchlist
uv run python radar.py summary

# 3. Run a real-time TED API scan for ANY European buyer
uv run python radar.py scan "Turun kaupunki"
uv run python radar.py scan "Region Stockholm"

# 4. Inspect, sweep, or chat with the 3 persistent 24/7 Maritime supplier agents
uv run python radar.py maritime --status
uv run python radar.py maritime --sweep --agent watchdog-nordic-cloud
uv run python radar.py maritime --chat "Which Finnish buyers have open 2027 leads?" --agent watchdog-nordic-cloud

# 5. Re-run rule discovery, chronological backtesting & rebuild viewer/index.html
uv run python radar.py build
```

---

## Evidence: placebo and held-out backtests

[`analysis/`](analysis/README.md) puts 18 public signals through the same explicit tests: a placebo baseline, a held-out split and dated TED cases. Three predict tenders: **a procedure closed with no winner is re-run within 9 months 4.8x as often as an awarded one** (the same idea as PB-08), insurance contract end dates (2.75x), and reforms that create or merge a buyer. `analysis/results/cancel_radar_now.csv` lists 1,208 open no-winner procedures from May–Nov 2026.
