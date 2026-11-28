"""Forward radar (as of 2026-11-28), revised after the held-out test:
insurance/finance (CPV 66) contracts ending in the next 3-18 months with no matched re-tender yet.
No score: single bid is shown as a sales angle only (it did not predict timing, lift 0.99x)."""
import pandas as pd
a=pd.read_parquet("awards_parsed_rarity.parquet"); m=pd.read_parquet("retender_matches.parquet")
TODAY=pd.Timestamp("2026-11-28")
r=a[(a.cpv.str[:2]=="66")&(a.predicted_end>=TODAY+pd.DateOffset(months=3))&(a.predicted_end<=TODAY+pd.DateOffset(months=18))].copy()
r=r[~r.award.isin(m.award)]
r["title_short"]=r.title.str.split(" – ").str[-1].str[:90]
r["single_bid"]=r.bids==1
r=r.drop_duplicates(["buyer_key","title_short"]).sort_values("predicted_end")
cols=["predicted_end","country","buyer","title_short","winner","bids","single_bid","renewals","value","currency","award"]
r[cols].to_csv("radar_now.csv",index=False)
print(len(r),"open insurance/finance contracts;",r.single_bid.sum(),"single-bid"); print(r.country.value_counts().to_dict())
