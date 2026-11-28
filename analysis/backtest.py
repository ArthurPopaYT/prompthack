"""Contract-expiry radar: backtest on TED award notices.

Rule (fully explicit, no model):
  1. From each award notice, read the contract duration (BT-36) and start date
     (BT-536) or explicit end date (BT-537); fall back to conclusion date, then to
     the publication date, as the start.
  2. Predicted end = explicit end, else start + duration.
  3. Flag date = predicted end - LEAD months (the moment a supplier should start
     talking to the buyer). The signal itself was public on the award's
     publication date.
  4. A "hit" = the same buyer publishes a new call (or prior information notice)
     in the same CPV class (first 5 digits) inside the window
     [predicted end - 18 months, predicted end + 6 months].
  5. Placebo: the same check in a window shifted 12 months earlier, to show the
     timing (not just "buyer buys this again eventually") carries the signal.
"""
import json, re, sys, unicodedata
from datetime import date, timedelta
import pandas as pd

RAW = "raw"
OBS_END = pd.Timestamp("2026-11-27")      # last day of data we can observe
WIN_BEFORE, WIN_AFTER = 18, 6             # match window around predicted end (months)
PLACEBO_SHIFT = 12

def first_text(v):
    if isinstance(v, dict):
        for lang in ("eng", "fin", "swe", "dan", "nor", "nob"):
            if v.get(lang): return v[lang][0] if isinstance(v[lang], list) else v[lang]
        x = next(iter(v.values()), None); return x[0] if isinstance(x, list) else x
    if isinstance(v, list): return v[0] if v else None
    return v

def norm_name(s):
    if not s: return None
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"\b(oy|ab|as|a/s|kommune|kunta|stad|kaupunki|the|of)\b", " ", s)
    return re.sub(r"[^a-z0-9]+", "", s) or None

def d(v):
    v = first_text(v)
    if not v: return pd.NaT
    return pd.to_datetime(str(v)[:10], errors="coerce")

def months(dur):
    if not isinstance(dur, list) or not dur: return None
    x = dur[0]
    try: val = float(x.get("value"))
    except (TypeError, ValueError): return None
    unit = (x.get("unit") or "").upper()
    return {"MONTH": val, "YEAR": val * 12, "DAY": val / 30.44, "WEEK": val / 4.35}.get(unit)

def bids(row):
    vals, codes = row.get("BT-759-LotResult") or [], row.get("BT-760-LotResult") or []
    t = [int(v) for v, c in zip(vals, codes) if c == "tenders" and str(v).isdigit()]
    return min(t) if t else None   # lowest bid count across lots

def load(path):
    return [json.loads(l) for l in open(path)]

def awards_table():
    rows = []
    for r in load(f"{RAW}/awards_nordic_2023_2024.jsonl"):
        cpv = (r.get("classification-cpv") or [None])[0]
        dur = months(r.get("BT-36-Lot"))
        pub = d(r.get("publication-date"))
        start = d(r.get("contract-duration-start-date-lot"))
        conc = d(r.get("contract-conclusion-date"))
        end_explicit = d(r.get("contract-duration-end-date-lot"))
        if pd.notna(end_explicit):
            end, basis = end_explicit, "explicit end date"
        elif dur:
            base, basis = (start, "start+duration") if pd.notna(start) else \
                          (conc, "conclusion+duration") if pd.notna(conc) else (pub, "publication+duration")
            end = base + pd.DateOffset(months=round(dur))
        else:
            continue
        rows.append(dict(
            award=r["publication-number"], published=pub, buyer=first_text(r.get("buyer-name")),
            buyer_key=norm_name(first_text(r.get("buyer-name"))), country=first_text(r.get("buyer-country")),
            cpv=cpv, cpv5=cpv[:5] if cpv else None, title=first_text(r.get("notice-title")),
            winner=first_text(r.get("winner-name")), bids=bids(r), duration_m=dur,
            renewals=first_text(r.get("renewal-maximum-lot")), framework=first_text(r.get("framework-agreement-lot")),
            value=r.get("total-value"), currency=first_text(r.get("total-value-cur")),
            predicted_end=end, end_basis=basis))
    return pd.DataFrame(rows)

def calls_table():
    rows = []
    for r in load(f"{RAW}/calls_nordic_2024_2026.jsonl"):
        for c in set(x[:5] for x in (r.get("classification-cpv") or []) if x):
            rows.append(dict(call=r["publication-number"], call_published=d(r.get("publication-date")),
                             call_type=r.get("notice-type"), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                             cpv5=c, call_title=first_text(r.get("notice-title"))))
    return pd.DataFrame(rows).drop_duplicates(["call", "buyer_key", "cpv5"])

def match(a, c, shift=0):
    lo = a.predicted_end - pd.DateOffset(months=WIN_BEFORE + shift)
    hi = a.predicted_end + pd.DateOffset(months=WIN_AFTER - shift)
    m = a[["award", "buyer_key", "cpv5", "published", "predicted_end"]].assign(lo=lo, hi=hi) \
        .merge(c, on=["buyer_key", "cpv5"])
    m = m[(m.call_published >= m.lo) & (m.call_published <= m.hi) &
          (m.call_published > m.published + pd.Timedelta(days=60))]
    return m.sort_values("call_published").drop_duplicates("award")

if __name__ == "__main__":
    a = awards_table(); c = calls_table()
    print(f"awards with a usable end date: {len(a)}  | later calls/PINs (buyer x cpv5 rows): {len(c)}")
    print(a.end_basis.value_counts().to_dict())
    # evaluable: the whole match window must be observable, so predicted_end + WIN_AFTER <= OBS_END
    ev = a[(a.predicted_end + pd.DateOffset(months=WIN_AFTER) <= OBS_END) &
           (a.predicted_end - pd.DateOffset(months=WIN_BEFORE) >= pd.Timestamp("2024-06-01")) &
           a.buyer_key.notna() & a.cpv5.notna()].copy()
    hits = match(ev, c); plac = match(ev, c, shift=PLACEBO_SHIFT)
    ev["hit"] = ev.award.isin(hits.award); ev["placebo_hit"] = ev.award.isin(plac.award)
    ev = ev.merge(hits[["award", "call", "call_published", "call_type", "call_title"]], on="award", how="left")
    ev["months_before_end"] = (ev.predicted_end - ev.call_published).dt.days / 30.44
    ev["signal_lead_months"] = (ev.call_published - ev.published).dt.days / 30.44
    print(f"\nevaluable awards (window fully observable): {len(ev)}")
    print(f"re-tender found in predicted window: {ev.hit.mean():.1%}   placebo window (12m earlier): {ev.placebo_hit.mean():.1%}")
    for label, sub in [("single bid", ev[ev.bids == 1]), ("2+ bids", ev[ev.bids >= 2]), ("bids unknown", ev[ev.bids.isna()])]:
        if len(sub): print(f"  {label:12s} n={len(sub):5d}  hit={sub.hit.mean():.1%}  placebo={sub.placebo_hit.mean():.1%}")
    h = ev[ev.hit]
    print(f"\nfor hits: call came {h.months_before_end.median():.1f} months before predicted end (median); "
          f"signal was public {h.signal_lead_months.median():.1f} months before the call (median)")
    ev.to_parquet("backtest_results.parquet"); a.to_parquet("awards_parsed.parquet"); c.to_parquet("calls_parsed.parquet")
