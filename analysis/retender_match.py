"""Match an award to its re-tender: same buyer + same CPV division (2 digits) + similar title.
Title = the buyer's own text after the last ' – ' in the TED title; similarity = token Jaccard."""
import re, pandas as pd, numpy as np
a=pd.read_parquet("awards_parsed_rarity.parquet"); c=pd.read_parquet("calls_cpv8.parquet")
a=a[(a.predicted_end<"2040")&(a.predicted_end > a.published + pd.DateOffset(months=6))].copy()
STOP=set("og och ja and of the for af til av i på pa till hankinta udbud upphandling anskaffelse rammeavtale ramavtal rammeaftale puitejärjestely framework agreement agreements contract procurement services service tjenester tjänster palvelut ydelser levering leverans delivery 2023 2024 2025 2026 2027 the".split())
def toks(t):
    t=str(t).split(" – ")[-1].lower()
    return frozenset(w for w in re.findall(r"[a-zåäöæøü]{3,}", t) if w not in STOP)
a["tok"]=a.title.map(toks); c["tok"]=c.call_title.map(toks); c["div"]=c.cpv.str[:2]; a["div"]=a.cpv.str[:2]
cc=c.drop_duplicates(["call","buyer_key","div"])
m=a[["award","buyer_key","div","published","predicted_end","tok"]].merge(cc[["call","buyer_key","div","call_published","call_title","tok"]],on=["buyer_key","div"],suffixes=("","_c"))
m=m[m.call_published>m.published+pd.Timedelta(days=60)]
m["sim"]=[len(x&y)/max(len(x|y),1) for x,y in zip(m.tok,m.tok_c)]
m["shared"]=[len(x&y) for x,y in zip(m.tok,m.tok_c)]
m=m[(m.sim>=0.4)&(m.shared>=2)]
m.drop(columns=["tok","tok_c"]).to_parquet("retender_matches.parquet")
print("awards with a title-matched later call:", m.award.nunique(), "of", len(a))
a["q"]=a.published.dt.to_period("Q").astype(str)
a["placebo_end"]=a.groupby(["country","q"]).predicted_end.transform(lambda s: s.sample(frac=1,random_state=1).values)
OBS_LO,OBS_HI=pd.Timestamp("2024-06-01"),pd.Timestamp("2026-11-27")
def curve(sub,endcol):
    mm=m.merge(sub[["award",endcol]].rename(columns={endcol:"E"}),on="award")
    mm["k"]=np.floor((mm.call_published-mm.E).dt.days/30.44).astype(int)
    hits=mm.drop_duplicates(["award","k"]).groupby("k").award.nunique(); out={}
    for k in range(-30,13):
        s=sub[endcol]+pd.DateOffset(months=k)
        obs=(s>=OBS_LO)&(s+pd.DateOffset(months=1)<=OBS_HI)&(s>sub.published+pd.Timedelta(days=60))
        out[k]=(int(obs.sum()),int(hits.get(k,0)))
    return out
bands=[("-30..-19",range(-30,-18)),("-18..-13",range(-18,-12)),("-12..-7",range(-12,-6)),("-6..-1",range(-6,0)),("0..+5",range(0,6)),("+6..+12",range(6,13))]
curves={}
for name,mask in {"ALL":a.award.notna(),"RARE (1 award buyer+CPV8)":a.buyer_cpv_awards==1,"ROUTINE (3+)":a.buyer_cpv_awards>=3,"SINGLE-BID":a.bids==1}.items():
    sub=a[mask]; R,P=curve(sub,"predicted_end"),curve(sub,"placebo_end"); curves[name]=(R,P)
    print(f"\n== {name} (awards {len(sub)})")
    for b,ks in bands:
        n=sum(R[k][0] for k in ks); h=sum(R[k][1] for k in ks); n2=sum(P[k][0] for k in ks); h2=sum(P[k][1] for k in ks)
        r1,r2=h/max(n,1),h2/max(n2,1); print(f"  {b:9s} real {r1:6.2%}/mo  placebo {r2:6.2%}/mo  lift {r1/r2 if r2 else float('nan'):.2f}x  (obs={n})")
pd.to_pickle(curves,"curves.pkl")
