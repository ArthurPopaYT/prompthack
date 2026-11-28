"""Pull Kolada (Swedish municipal statistics, public API v3) for all municipalities."""
import json, urllib.request, pandas as pd
def get(url):
    out=[]
    while url:
        d=json.load(urllib.request.urlopen(url, timeout=120)); out+=d["values"]; url=d.get("next_url")
    return out
KPIS={"N03148":"invest_total_kr_inv","N03150":"invest_education_kr_inv","N03160":"invest_care_kr_inv","N03162":"invest_infra_kr_inv","N01951":"population"}
rows=[]
for k,name in KPIS.items():
    for r in get(f"https://api.kolada.se/v3/data/kpi/{k}/year/2019,2020,2021,2022,2023,2024,2025"):
        v=[x["value"] for x in r["values"] if x.get("gender")=="T" and x.get("value") is not None]
        if v: rows.append((r["municipality"], r["period"], name, v[0]))
d=pd.DataFrame(rows,columns=["muni","year","kpi","value"]).pivot_table(index=["muni","year"],columns="kpi",values="value").reset_index()
m=pd.DataFrame(get("https://api.kolada.se/v3/municipality"))[["id","title","type"]].rename(columns={"id":"muni"})
d=d.merge(m,on="muni"); d.to_csv("kolada/kolada_sweden.csv",index=False)
print(d.groupby("year")[list(KPIS.values())].count()); print(d.type.value_counts().to_dict())
