"""Exposure-corrected rate of new calls by month relative to predicted contract end."""
import pandas as pd, numpy as np
a = pd.read_parquet("awards_parsed.parquet").dropna(subset=["buyer_key","cpv5"])
c = pd.read_parquet("calls_parsed.parquet")
c = c[c.call_type.str.startswith("cn")]                       # real calls for competition only
OBS_LO, OBS_HI = pd.Timestamp("2024-06-01"), pd.Timestamp("2026-11-27")
a = a[(a.predicted_end > a.published + pd.DateOffset(months=6))]   # ignore very short contracts
m = a.merge(c, on=["buyer_key","cpv5"])
m = m[m.call_published > m.published + pd.Timedelta(days=60)]
m["k"] = np.floor((m.call_published - m.predicted_end).dt.days / 30.44).astype(int)
hits = m.drop_duplicates(["award","k"]).groupby("k").award.nunique()
rows=[]
for k in range(-36, 13):
    s = a.predicted_end + pd.DateOffset(months=k)
    obs = (s >= OBS_LO) & (s + pd.DateOffset(months=1) <= OBS_HI) & (s > a.published + pd.Timedelta(days=60))
    n = int(obs.sum()); h = int(hits.get(k, 0))
    if n >= 200: rows.append((k, n, h, h/n))
t = pd.DataFrame(rows, columns=["month_vs_end","awards_observable","with_new_call","rate"])
pd.set_option("display.width",200); print(t.to_string(index=False, formatters={"rate":"{:.2%}".format}))
t.to_csv("timing_curve.csv", index=False)
