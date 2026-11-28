"""Tighter test: exact 8-digit CPV + same buyer, rate vs. a calendar-matched control.
Control for each (award, month): same buyer & CPV8 but using a *different* award's end date
(shuffle predicted_end within the same buyer-country & award-quarter) -> removes calendar/volume trend."""
import json, pandas as pd, numpy as np
from backtest import first_text, norm_name, d
rng = np.random.default_rng(0)
a = pd.read_parquet("awards_parsed.parquet").dropna(subset=["buyer_key","cpv"])
a = a[a.predicted_end > a.published + pd.DateOffset(months=6)].copy()
rows=[]
for l in open("raw/calls_nordic_2024_2026.jsonl"):
    r=json.loads(l)
    if not r.get("notice-type","").startswith("cn"): continue
    for cpv in set(r.get("classification-cpv") or []):
        rows.append((r["publication-number"], d(r.get("publication-date")), norm_name(first_text(r.get("buyer-name"))), cpv))
c = pd.DataFrame(rows, columns=["call","call_published","buyer_key","cpv"]).drop_duplicates()
a["q"] = a.published.dt.to_period("Q").astype(str)
a["placebo_end"] = a.groupby(["country","q"]).predicted_end.transform(lambda s: s.sample(frac=1, random_state=1).values)
OBS_LO, OBS_HI = pd.Timestamp("2024-06-01"), pd.Timestamp("2026-11-27")
def curve(endcol):
    m = a[["award","buyer_key","cpv","published",endcol]].merge(c, on=["buyer_key","cpv"])
    m = m[m.call_published > m.published + pd.Timedelta(days=60)]
    m["k"] = np.floor((m.call_published - m[endcol]).dt.days/30.44).astype(int)
    hits = m.drop_duplicates(["award","k"]).groupby("k").award.nunique()
    out={}
    for k in range(-24, 13):
        s = a[endcol] + pd.DateOffset(months=k)
        obs = (s>=OBS_LO)&(s+pd.DateOffset(months=1)<=OBS_HI)&(s>a.published+pd.Timedelta(days=60))
        out[k]=(int(obs.sum()), int(hits.get(k,0)))
    return out
real, plac = curve("predicted_end"), curve("placebo_end")
print(" k   n_real  rate_real  rate_placebo  lift")
for k in range(-24,13):
    (n,h),(n2,h2)=real[k],plac[k]
    if n>=300 and n2>=300:
        r1,r2=h/n,h2/n2; print(f"{k:3d} {n:7d}   {r1:6.2%}     {r2:6.2%}    {r1/r2 if r2 else float('nan'):4.2f}x")
