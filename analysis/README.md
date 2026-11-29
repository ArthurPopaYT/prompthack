# Analysis: which public signals really predict a tender?

The evidence behind SignalBefore. Every signal goes through the same tests, so their results can be compared:
explicit rules, a **placebo** comparison, a **held-out** split, and dated X → Y cases anyone can open on TED.

Data: TED (Finland, Sweden, Denmark, Norway), award notices Nov 2023 – Jun 2025, calls Jun 2024 – Nov 2026.
Also Kolada (Swedish municipal statistics), Kohesio (EU cohesion funding) and Arbetsförmedlingen job ads (JobTech API).

## Result: 18 signals tested (17 rows), 3 pass

| Signal | Result | Verdict |
|---|---|---|
| **Procedure closed with no winner** (TED BT-142 = `clos-nw`, `PB-08`) | Re-run by the same buyer within 9 months **21.6% vs 4.5%** for awarded procedures (**4.8x**, `n=4,761`). By `BT-144` reason: about **25% (5.6–5.7x)** when bids came in but none was accepted (`one-admis`, `tch-pr-error`, `rev-buyer`), **16.4% (3.7x)** when no bids were received, 10.9% when no reason is stated (`verify_bt144_bt127.py`) | **Use** (strongest) |
| **Planning notice stated launch date** (`pin-only` `BT-127`, `PB-07`) | **16.6%** (`731/4,396`) strict title-matched call within `[-7d, +30d]` of stated `BT-127` date vs **8.5%** with 30 country+year placebo dates (**1.96x**); holds in all 4 countries (1.90–2.16x) and both time halves (2.09x / 1.86x). Only 33% of these PINs are followed by any matching call (`verify_bt144_bt127.py`) | **Use** |
| **Insurance contract end date** (CPV 66) | **21.3%** (`10/47`) near-end call rate; **2.75x** vs 30 matched placebo shuffles; above 1x in all four held-out halves | **Use** |
| **Reform creates or merges a buyer** | 2 reforms, 11 dated tenders; tells you which consolidated buyer will sign. Merged regions tendered audit and insurance at about the same rate as unchanged regions (1.7% vs 1.4% of calls), so not a tested lift | **Who to watch** |
| EU research grant (CORDIS → equipment tender, `PB-03`) | **48.5% vs 4.8%** equal-volume buyer placebo (**10.16x**, `n=262`); same-buyer timing shuffle = **1.02x** | Who to watch, not when |
| Cross-CPV supply-chain cascade (`PB-01`) | **38.5% vs 8.4%** equal-volume buyer placebo (**4.59x**, `n=2,277`); same-buyer timing shuffle = **1.00x** | Who to watch, not when |
| Government GitHub repo → IT tender (`PB-04`) | **19.8% vs 7.9%** equal-volume buyer placebo (**2.50x**, `n=353`); same-buyer timing shuffle = **0.99x** | Who to watch, not when |
| EU cohesion funding received (Kohesio) | Funded municipalities tender ~40% more of *everything*; no change over time | Who to watch, not when |
| Hiring procurement staff (job ads, `PB-06`) | Hiring municipalities tender 42% more (p < 0.001); no change over time | Who to watch, not when |
| Contract end date, other categories | ~1.2x overall; choosing a category from the data fails out of sample (ranks 6th of 8) | Calendar only |
| Single-bid incumbent (`PB-05`) | **0.99x** for timing (`15/281` = 5.3% vs matched placebo end dates) | Sales angle only |
| Contract modification notice (`PB-02`) | **3.3%** followed by a new tender vs **4.5%** baseline (**0.73x**) | Rejected |
| Hiring construction project managers | +29% construction tenders (p = 0.10) | Weak lead |
| Zoning for new homes (Kolada) | +38% construction tenders (p = 0.10); other tenders unchanged | Weak lead |
| Investment growth, debt growth, population growth, pupil and elderly forecasts | No significant effect across 232 Swedish municipalities | Rejected / not proven |
| Renewal options | 4 hits; shifting the date made it worse | Inconclusive |
| Buyer size; advisor hired first *(2 signals grouped)* | No difference | Rejected |

**How this relates to SignalBefore's engine rules (`outputs/rules.json`).** `PB-08` (zero-bid re-drop, `4.5x` broader same-CPV buyer activity in engine) is the same idea as the strict title-matched no-winner signal (`4.8x` on `4,761` Nordic procedures). `PB-05` (single-bid expiry, `8.4x` vs raw buyer baseline) does **not** reproduce against a matched-date placebo (`0.99x`), so the scorecard rejects its timing claim. Meanwhile `PB-07`, `PB-03`, `PB-01`, and `PB-04` (`pending_placebo_test.py`) show `2.5x–20.6x` lift over **equal-volume buyers in the same country** (matched by annual tender-volume quartile) while staying near `1.0x–1.34x` under same-buyer date shuffles — proving they identify *who* to watch rather than exact tender month.

## Method

1. **Predicted end**: end date stated in the award notice (BT-537), or start/conclusion/publication + duration (BT-36).
2. **Re-tender match**: same buyer + same CPV division + similar title (token Jaccard ≥ 0.4 **and** ≥ 2 shared
   meaningful words). The 2-word rule matters: without it, code-like titles such as "Amgros 2024 1.351.b" match
   each other and inflate the results.
3. **Placebo**: give each award a fake end date taken from another award in the same country and quarter, over
   30 random draws. Lift = real hit rate ÷ placebo hit rate. This removes calendar and notice-volume effects.
4. **Held-out**: choose on one half of the data (by date, then by country) and score on the other.
5. **Municipal signals** (Sweden): split the 232 municipalities into thirds by signal. Compare tenders per 10,000
   inhabitants in the 12 months after the signal was public, and the change against the 12 months before.
   Shuffle the signal 2,000 times for a p-value, and check a control category the signal should not predict.

## Live lists

- `results/cancel_radar_now.csv`: **1,208** Nordic procedures that closed with no winner (May–Nov 2026) and have
  not been re-run yet. At the historical rate, about 250 come back within 9 months, most within 3.
- `results/radar_now.csv`: insurance and finance contracts ending in the next 3–18 months.

## Re-run

From this folder (`uv sync` at the repo root installs pandas and pyarrow):

```bash
python ted_pull.py '<TED expert query>' raw/<file>.jsonl     # queries listed below; ~5 min each
python backtest.py && python timing_by_rarity.py && python clean_awards.py && python retender_match.py
python seeds.py; python holdout.py; python hit_rate.py      # signal 1
python pull_results.py; python cancel_test.py; python cancel_radar_now.py   # no-winner signal
python kolada_pull.py; python kohesio_pull.py; python jobs_pull.py
python budget_growth_test.py; python municipal_signals_test.py
```

TED queries:
- Awards: `notice-type IN (can-standard can-social can-desg can-tran) AND buyer-country IN (FIN SWE DNK NOR) AND publication-date>=20231101<=20241231` → `raw/awards_nordic_2023_2024.jsonl`
- Calls: `notice-type IN (cn-standard cn-social cn-desg pin-only pin-cfc-standard pin-cfc-social pin-buyer pin-rtl pin-tran) AND buyer-country IN (FIN SWE DNK NOR) AND publication-date>=20240601<=20261127` → `raw/calls_nordic_2024_2026.jsonl`
- Results incl. no-winner: same as awards with `publication-date>=20231101<=20250630` → `raw/results_nordic_2023_2025.jsonl` (fields incl. `BT-142-LotResult`)
- Modifications: `notice-type IN (can-modif) AND …` → `raw/modif_nordic_2024_2025.jsonl`
- Live no-winner list: results with `publication-date>=20260501<=20261127` → `raw/results_nordic_2026.jsonl`

`pull_results.py` fetches the result, modification and live no-winner notices.
The reform signal (signal 2) was checked by hand from law texts and TED; its script (`reform_check.py`) is not yet in this folder.
Raw pulls (~400 MB) and intermediate parquet files are git-ignored and rebuilt by the scripts.

## Limits

- The insurance result rests on 21 re-tenders; about 3 in 4 insurance contracts show no matching re-tender near their end.
- About 4 in 5 no-winner procedures are not re-run on TED within 9 months (dropped, bought below threshold, or re-scoped).
- Title matching misses some true re-tenders and counts some sibling purchases; the placebo controls for the latter.
- Municipal signals are tested for Sweden only (Kolada). The Viran tender documents are almost all 2026 calls,
  so they cannot test renewal options on 2023–2024 contracts.
