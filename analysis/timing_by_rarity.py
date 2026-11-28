"""Step 1: does the expiry signal get sharper for RARE purchases?
Rarity is measured only from information public at signal time: how many award notices the same
buyer published for the same CPV8 during Nov 2023 - Dec 2024 (the award pull)."""
import json, pandas as pd, numpy as np
from backtest import first_text, norm_name, d
a = pd.read_parquet("awards_parsed.parquet").dropna(subset=["buyer_key","cpv"])
freq = a.groupby(["buyer_key","cpv"]).award.nunique().rename("buyer_cpv_awards")
bsize = a.groupby("buyer_key").award.nunique().rename("buyer_awards")
a = a.join(freq, on=["buyer_key","cpv"]).join(bsize, on="buyer_key")
a = a[a.predicted_end > a.published + pd.DateOffset(months=6)].copy()
rows=[]
for l in open("raw/calls_nordic_2024_2026.jsonl"):
    r=json.loads(l)
    if not r.get("notice-type","").startswith("cn"): continue
    for cpv in set(r.get("classification-cpv") or []):
        rows.append((r["publication-number"], d(r.get("publication-date")), norm_name(first_text(r.get("buyer-name"))), cpv, first_text(r.get("notice-title"))))
c = pd.DataFrame(rows, columns=["call","call_published","buyer_key","cpv","call_title"]).drop_duplicates(["call","buyer_key","cpv"])
c.to_parquet("calls_cpv8.parquet")
a["q"]=a.published.dt.to_period("Q").astype(str)
OBS_LO, OBS_HI = pd.Timestamp("2024-06-01"), pd.Timestamp("2026-11-27")
def curve(sub, endcol):
    m = sub[["award","buyer_key","cpv","published",endcol]].merge(c, on=["buyer_key","cpv"])
    m = m[m.call_published > m.published + pd.Timedelta(days=60)]
    m["k"] = np.floor((m.call_published - m[endcol]).dt.days/30.44).astype(int)
    hits = m.drop_duplicates(["award","k"]).groupby("k").award.nunique()
    out={}
    for k in range(-24,13):
        s=sub[endcol]+pd.DateOffset(months=k)
        obs=(s>=OBS_LO)&(s+pd.DateOffset(months=1)<=OBS_HI)&(s>sub.published+pd.Timedelta(days=60))
        out[k]=(int(obs.sum()), int(hits.get(k,0)))
    return out
groups = {"RARE: 1 award for buyer+CPV8, buyer <20 awards": (a.buyer_cpv_awards==1)&(a.buyer_awards<20),
          "RARE-ish: 1 award for buyer+CPV8 (any buyer)": a.buyer_cpv_awards==1,
          "ROUTINE: 3+ awards for buyer+CPV8": a.buyer_cpv_awards>=3}
res=[]
for name,mask in groups.items():
    sub=a[mask].copy()
    sub["placebo_end"]=sub.groupby(["country","q"]).predicted_end.transform(lambda s: s.sample(frac=1,random_state=1).values)
    R,P=curve(sub,"predicted_end"),curve(sub,"placebo_end")
    print(f"\n== {name}  (awards: {len(sub)})")
    for band,ks in [("-24..-13",range(-24,-12)),("-12..-1",range(-12,0)),("0..+12",range(0,13))]:
        n=sum(R[k][0] for k in ks); h=sum(R[k][1] for k in ks); n2=sum(P[k][0] for k in ks); h2=sum(P[k][1] for k in ks)
        r1,r2=h/max(n,1),h2/max(n2,1); print(f"  months {band:9s} real {r1:6.2%}/mo  placebo {r2:6.2%}/mo  lift {r1/r2 if r2 else float('nan'):.2f}x  (n={n})")
        res.append((name,band,r1,r2))
a.to_parquet("awards_parsed_rarity.parquet")
