"""Out of contracts whose full ±6-month window around predicted end is observable, what share got a matched re-tender in it?"""
import pandas as pd, numpy as np
a=pd.read_parquet("awards_parsed_rarity.parquet"); m=pd.read_parquet("retender_matches.parquet")
a=a[(a.predicted_end<"2040")&(a.predicted_end>a.published+pd.DateOffset(months=6))].copy()
a["d"]=a.cpv.str[:2]
LO,HI=pd.Timestamp("2024-06-01"),pd.Timestamp("2026-11-27")
w=a[(a.predicted_end-pd.DateOffset(months=6)>=LO)&(a.predicted_end+pd.DateOffset(months=6)<=HI)].copy()
mm=m.merge(w[["award"]],on="award")
mm=mm[(mm.call_published>=mm.predicted_end-pd.DateOffset(months=6))&(mm.call_published<=mm.predicted_end+pd.DateOffset(months=6))]
w["hit"]=w.award.isin(mm.award)
def show(lbl,s): print(f"{lbl:32s} n={len(s):5d}  hit={s.hit.sum():4d}  rate={s.hit.mean():.1%}")
show("all",w); show("66 insurance/finance",w[w.d=="66"]); show("66 single-bid",w[(w.d=="66")&(w.bids==1)])
show("single-bid, all categories",w[w.bids==1]); show("45 construction",w[w.d=="45"])
# insurance check: how many with an end in Q4/Q1 (calendar-year renewal)?
i=w[w.d=="66"]; print("\ninsurance ends by month:", i.predicted_end.dt.month.value_counts().sort_index().to_dict())
print("insurance misses (sample):"); print(i[~i.hit][["buyer","title","predicted_end","bids"]].head(8).to_string(index=False))
