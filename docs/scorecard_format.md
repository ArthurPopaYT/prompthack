# `outputs/scorecard.json` — the one shared file

The **analysis side** (`analysis/`) writes this file. The **product side** (`src/build_viewer.py`, the viewer, the pitch)
only reads it. Nobody types a number by hand anywhere else, so the app and the write-up cannot disagree.

- Owner of the file: analysis side. Product side never edits it except the clearly marked first draft.
- Change the format only by agreement; bump `schema_version` when you do.
- Every field marked *nullable* may be `null`; the viewer hides what is missing.

## Top level

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | int | `1` for this format |
| `generated_at` | `YYYY-MM-DD` | Date the numbers were produced |
| `generated_by` | string | Script that produced it, e.g. `analysis/make_scorecard.py` |
| `status` | `"draft"` \| `"final"` | Viewer shows a "draft numbers" badge until `final` |
| `headline` | object | The 4 numbers on top of the page (below) |
| `story` | object, nullable | The opening live story (below) |
| `rules` | list of rule objects | Every signal tested, including rejected ones |
| `live_lists` | list | Pointers to live CSV lists |

### `headline`

| Field | Type | Example |
|---|---|---|
| `signals_tested` | int | `18` |
| `signals_passed` | int | `3` |
| `best_rule_id` | string | `"no_winner"` |
| `best_hit_rate` | float 0–1 | `0.216` |
| `best_baseline_rate` | float 0–1 | `0.045` |
| `best_median_lead_months` | float | `2.3` |
| `open_live_count` | int | `1208` |
| `open_live_label` | string | `"open no-winner procedures (May–Nov 2026)"` |

### `story` (nullable)

| Field | Type |
|---|---|
| `rule_id` | id of a rule in `rules` |
| `buyer`, `country` | string |
| `title` | string — the procedure title |
| `signal_date` | `YYYY-MM-DD` — when it closed with no winner |
| `signal_ref`, `signal_url` | TED publication number and URL |
| `value`, `currency` | number, string — nullable |
| `expected_window_start`, `expected_window_end`, `expected_median_date` | `YYYY-MM-DD` |
| `pitch` | list of short strings — the 3–4 sentences said on stage |
| `next_steps` | list of strings — what the supplier does now |

### Rule object

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable id, e.g. `no_winner`, `insurance_end` |
| `name` | string | Plain-language name |
| `signal` | string | What is public on Date X |
| `predicts` | string | What it predicts (Date Y) |
| `tier` | `use` \| `who` \| `not_proven` \| `pending` | `use` = tells you **when** to call; `who` = tells you **who** to watch; `not_proven` = tested and rejected / weak / inconclusive; `pending` = engine rule not yet re-scored with placebo |
| `verdict` | string | Short verdict, e.g. `"Use (strongest)"`, `"Rejected"` |
| `lift` | float, nullable | Hit rate ÷ comparison rate |
| `lift_basis` | string, nullable | What the lift compares against, e.g. `"placebo end dates"`, `"awarded procedures"`, `"buyer baseline (engine)"` |
| `hit_rate` | float 0–1, nullable | How often the rule is right |
| `baseline_rate` | float 0–1, nullable | Comparison rate |
| `n_events`, `n_hits` | int, nullable | Sample behind `hit_rate` |
| `sample` | string, nullable | Free-text sample description |
| `heldout` | string, nullable | Held-out result in words |
| `heldout_passed` | bool, nullable | `true` / `false` / `null` (not run) |
| `median_lead_months` | float, nullable | Signal → tender, median |
| `engine_rule` | string, nullable | Matching SignalBefore rule (`PB-01` … `PB-08`) |
| `engine_lift` | float, nullable | That rule's lift in `outputs/rules.json`, for comparison |
| `source` | `analysis` \| `engine` | Where the numbers come from |
| `examples` | `{ "hits": [...], "misses": [...] }` | A few dated cases each (below) |

### Example object (inside `hits` / `misses`)

| Field | Type |
|---|---|
| `buyer`, `country` | string |
| `signal_date`, `signal_ref`, `signal_url`, `signal_title` | strings; date/ref/url nullable when no source notice publication is available |
| `predicted_end_date` | optional `YYYY-MM-DD` modeled insurance contract end date; never a notice publication date |
| `tender_date`, `tender_ref`, `tender_url`, `tender_title` | strings, **all null for a miss** |
| `lag_days` | int, nullable |
| `note` | string, nullable — e.g. why it missed |

### `live_lists[]`

| Field | Type |
|---|---|
| `id` | string, e.g. `cancel_radar_now` |
| `rule_id` | id of a rule |
| `title` | string |
| `path` | repo-relative CSV path, e.g. `analysis/results/cancel_radar_now.csv` |
| `count` | int |
| `note` | string, nullable |

The viewer embeds the first rows of each `path` if the file exists.

## Deterministic normalization and validation

Run `python scripts/validate_scorecard.py` to validate the analysis-to-viewer contract. Run `python scripts/validate_scorecard.py --write` to sync each `engine_lift` from the matching `playbook_id` in `outputs/rules.json`, normalize modeled insurance dates, and then validate. Analysis-owned hit rates and examples are preserved; this script does not recompute them.

The optional top-level `signal_counting` object explains why 18 tested signals appear in 17 rule rows: the `buyer_size_advisor` row groups Buyer size and advisor hired as two signals. The viewer shows `example_selection` when a rule's example list was selected for relevance rather than randomly.
