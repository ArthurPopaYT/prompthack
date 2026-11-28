# Analysis: which public signals really predict a tender?

The evidence behind SignalBefore. Every signal goes through the same tests, so their results can be compared:
explicit rules, a **placebo** comparison, a **held-out** split, and dated X → Y cases anyone can open on TED.

Data: TED (Finland, Sweden, Denmark, Norway), award notices Nov 2023 – Jun 2025, calls Jun 2024 – Nov 2026.
Also Kolada (Swedish municipal statistics), Kohesio (EU cohesion funding) and Arbetsförmedlingen job ads (JobTech API).

## Result: 18 signals tested, 3 predict tenders

| Signal | Result | Verdict |
|---|---|---|
| **Procedure closed with no winner** (TED BT-142 = `clos-nw`) | Re-run by the same buyer within 9 months **21.6% vs 4.5%** for awarded procedures (**4.8x**). Holds in every country (18–28%) and both time halves (13.4% / 27.3%). Median re-run 2.3 months later | **Use** (strongest) |
| **Insurance contract end date** (CPV 66) | **2.75x** vs placebo; above 1x in all four held-out halves; right about 1 time in 4 | **Use** |
| **Reform creates or merges a buyer** | 2 reforms, 11 dated tenders; tells you who will sign | **Use** (who) |
| Contract end date, other categories | ~1.2x overall; choosing a category from the data fails out of sample (ranks 6th of 8) | Calendar only |
| Single-bid incumbent | 0.99x for timing | Sales angle only |
| Contract modification notice | 3.3% followed by a new tender vs 4.5% baseline | Rejected |
| EU funding received (Kohesio) | Funded municipalities tender ~40% more of *everything*; no change over time | Who to watch, not when |
| Hiring procurement staff (job ads) | Hiring municipalities tender 42% more (p < 0.001); no change over time | Who to watch, not when |
| Hiring construction project managers | +29% construction tenders (p = 0.10) | Weak lead |
| Zoning for new homes (Kolada) | +38% construction tenders (p = 0.10); other tenders unchanged | Weak lead |
| Investment growth, debt growth, population growth, pupil and elderly forecasts | No significant effect | Rejected / not proven |
| Renewal options | 4 hits; shifting the date made it worse | Inconclusive |
| Buyer size, advisor hired first | No difference | Rejected |

**How this relates to SignalBefore's rules.** PB-08 (zero-bid re-drop, 4.33x) is the same idea as the no-winner
signal, and we measure it independently at 4.8x on 4,761 procedures. PB-05 (single-bid expiry, 7.35x) does **not**
reproduce here: with a placebo baseline, single-bid contracts are not re-tendered on time any more often than others.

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
