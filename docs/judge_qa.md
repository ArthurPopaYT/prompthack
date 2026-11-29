# Judge Q&A Cheat Sheet — SignalBefore

Short, direct answers for the 2–5 minute partner Q&A after your live demo. Every number matches `outputs/scorecard.json`, `outputs/notice_details.json`, and `outputs/metrics_summary.json`.

---

## 1. Viran — Data, Proof & Statistics

### Q1: "21.6% hit rate means almost 4 out of 5 alerts don't turn into a TED tender. Isn't that too noisy?"
**Answer:** Compared to cold-calling awarded contracts — where only **4.5%** come back within 9 months — **21.6%** is a **4.8×** jump in conversion, and the buyer's budget and need are already confirmed. That's also why we put misses right next to hits in the UI and call them leads to check, not guaranteed tenders.

### Q2: "How do we know your backtest doesn't suffer from lookahead bias or cherry-picking?"
**Answer:** Every signal on `Date X` is tested strictly forward in time on a chronological cohort with a complete 9-month observation window (`4,761` Nordic procedures, Nov 2023 – Jun 2025), and it holds in all four countries (`18–28%`) and both time halves (`13.4%` and `27.3%`). When we ran the exact same matched-placebo test on single-bid contract expiries, lift collapsed from `8.4×` engine lift to `0.99×` — so we rejected our own rule and left that failure visible in the Rules tab.

### Q3: "Why didn't you train an ML or LLM classifier to score buyers?"
**Answer:** Viran's brief explicitly asks for traceable steps with no black boxes, and bid teams won't call a public hospital because a neural net output `0.83`. Explicit rules tied to TED XML fields let any rep click straight to the source notice, verify why it fired in 6 seconds, and trust the lead.

### Q4: "What is your way to find new angles again and again — not just one rule?"
**Answer:** Two parts: first, our `analysis/` dual-placebo harness takes any candidate public stream, matches placebos by country, year/quarter, and **buyer annual tender-volume quartile** (removing buyer-size bias), checks held-out splits, and rejects noise automatically (`18` tested: `3` Use when, `6` Who to watch, `8` Rejected rows). Second, our `PB-01` Cross-CPV Supply-Chain Cascade Miner scans historical awards on training data (`≤ 2024`) to spot upstream purchases that precede downstream tenders at the same buyer (`4.6×` volume-adjusted buyer lift).

### Q5: "Did you use Viran's 5,877 extracted tender documents?"
**Answer:** We wrote `analysis/doc_expiry.py` to pull stated current-contract end dates in Swedish, Finnish, Danish, Norwegian, and English out of tender specs, while keeping our live demo reproducible from public TED v3 + eForms XML (`1,226` notices cached locally). Running that document extractor across Viran's full 80-country corpus is our immediate next step.

---

## 2. Legal, GDPR & Procurement Compliance

### Q6: "Is it legal for a supplier to contact a public buyer before a tender is published?"
**Answer:** Yes — **EU Directive 2014/24/EU Article 40** explicitly permits preliminary market consultations before launching a procurement, provided discussions don't distort competition or lock in one vendor's spec. Our Art. 40 brief generates neutral, technical questions (lot structure, timeline feasibility, open standards) designed for official market dialogue.

### Q7: "How do you handle procurement officers' personal data and Viran's dataset terms?"
**Answer:** Our eForms XML parser (`src/notice_details.py`) strips personal names and personal email addresses before saving to disk — `scripts/verify_contacts.py` verifies `0` personal addresses across all `1,226` cached notices (`188` shared procurement mailboxes). We surface organisation-level units, switchboards, portals, and review bodies only, keeping individual officers behind the official TED link.

---

## 3. Product & Viran Fit

### Q8: "How does 'What does your company sell?' match suppliers without hallucinating?"
**Answer:** It uses an explicit, inspectable lexicon (`164` product terms and `117` place terms in `src/pipeline.py`) mapped directly to CPV divisions and ISO country codes in the browser. There is zero LLM guesswork — every matched row shows the exact TED notice, disclosed value (`764` of `1,208` open procedures carry values), and matching category comparables (`46` dated `0-bid -> re-run` pairs).

### Q9: "How would this plug into Viran's existing product tomorrow?"
**Answer:** Viran already runs **Collect -> Match -> Qualify** on published tenders across 80+ countries. SignalBefore adds a **Pre-Publish** stage upstream of Collect using the exact same CPV + buyer entity graph, feeding Viran customers a 2-to-6-month early-engagement queue before the call for tenders exists.

---

## 4. Maritime Agent Challenge

### Q10: "What actually runs on Maritime vs. locally in the browser?"
**Answer:** We provisioned three isolated Maritime Agent Boxes (`watchdog-nordic-cloud`, `watchdog-medtech-lab`, `watchdog-infra-energy`) running `vm/agent_runner.py` v3 (paginated TED v3 `ITERATION` cursors). Each box queries `api.ted.europa.eu` for its vertical, stores seen notice IDs and `runs.jsonl` on its persistent `/data` volume, computes diffs against prior sweeps so nothing is alerted twice, and writes markdown briefings to `/data/briefings/`.

### Q11: "Does the 6-hour schedule run on its own right now?"
**Answer:** Yes — after diagnosing an initial `12:00 UTC` ZeroClaw config-reload bug (which we reported via `POST /api/v1/feedback`) and restarting ZeroClaw with OpenRouter (`google/gemini-2.5-flash`), Maritime's `0 */6 * * *` cron woke all 3 sleeping boxes overnight at **`00:00 UTC` and `06:00 UTC`** (`"trigger": "cron"` in `/data/runs.jsonl`), swept 2,500 TED notices per box into `/data`, and checkpoint-slept cleanly.

### Q12: "What happens during the live demo if venue Wi-Fi or the TED API goes down?"
**Answer:** Everything degrades cleanly without hiding the source: Tailwind CSS is pre-compiled inline (`0` CDN calls), all `1,208` open procedures and `1,226` eForms contact/reason records are cached on disk, `/api/scan` enforces a hard 12-second timeout with dated saved-scan fallback, and `--offline` serves the entire product locally.
