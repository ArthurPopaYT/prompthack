"""Angle tests on TED: (1) a procedure closed with NO winner -> is it re-run soon?  (2) a contract MODIFICATION
notice -> does a replacement tender follow?
Comparison group: ordinary result notices where a winner was selected (same countries, same months).
Re-run = same buyer + same CPV division + similar title (token Jaccard >= 0.4 and >= 2 shared meaningful words),
call for competition published 14 days to 9 months after the result notice (and 9-18 months, as a second window)."""
import json, re, pandas as pd, numpy as np
from backtest import first_text, norm_name, d
STOP = set("og och ja and of the for af til av i på pa till hankinta udbud upphandling anskaffelse rammeavtale ramavtal "
           "rammeaftale puitejärjestely framework agreement agreements contract procurement services service tjenester "
           "tjänster palvelut ydelser levering leverans delivery 2023 2024 2025 2026 2027 the".split())
def toks(t):
    t = str(t).split(" – ")[-1].lower()
    return frozenset(w for w in re.findall(r"[a-zåäöæøü]{3,}", t) if w not in STOP)

def load(path, kind):
    rows = []
    for l in open(path):
        r = json.loads(l); s = set(r.get("BT-142-LotResult") or [])
        rows.append(dict(nid=r["publication-number"], pub=d(r.get("publication-date")), kind=kind if kind else
                         ("no_winner" if s == {"clos-nw"} else "winner" if s == {"selec-w"} else "other"),
                         buyer=first_text(r.get("buyer-name")), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                         country=first_text(r.get("buyer-country")), cpv=(r.get("classification-cpv") or [""])[0],
                         title=first_text(r.get("notice-title"))))
    return pd.DataFrame(rows)

ev = pd.concat([load("raw/results_nordic_2023_2025.jsonl", None), load("raw/modif_nordic_2024_2025.jsonl", "modification")])
ev = ev[ev.kind.isin(["no_winner", "winner", "modification"]) & ev.buyer_key.notna()].copy()
ev["div"] = ev.cpv.str[:2]; ev["tok"] = ev.title.map(toks)

calls = []
for l in open("raw/calls_nordic_2024_2026.jsonl"):
    r = json.loads(l)
    if not r.get("notice-type", "").startswith("cn"): continue
    calls.append(dict(call=r["publication-number"], cpub=d(r.get("publication-date")), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                      div=(r.get("classification-cpv") or [""])[0][:2], ctitle=first_text(r.get("notice-title"))))
c = pd.DataFrame(calls); c["ctok"] = c.ctitle.map(toks)

m = ev[["nid", "buyer_key", "div", "pub", "tok"]].merge(c, on=["buyer_key", "div"])
m["shared"] = [len(a & b) for a, b in zip(m.tok, m.ctok)]
m["sim"] = [len(a & b) / max(len(a | b), 1) for a, b in zip(m.tok, m.ctok)]
m = m[(m.sim >= 0.4) & (m.shared >= 2)]
m["lag_days"] = (m.cpub - m["pub"]).dt.days
OBS_END = pd.Timestamp("2026-11-27")
res = []
for lo, hi, lab in [(14, 274, "0.5-9 months"), (274, 548, "9-18 months")]:
    hit = m[(m.lag_days >= lo) & (m.lag_days <= hi)].nid.unique()
    obs = ev[ev["pub"] + pd.Timedelta(days=hi) <= OBS_END]          # only events whose whole window is observable
    for k, g in obs.groupby("kind"):
        res.append(dict(window=lab, group=k, events=len(g), rerun=int(g.nid.isin(hit).sum()), rate=g.nid.isin(hit).mean()))
t = pd.DataFrame(res).pivot(index="group", columns="window", values=["events", "rate"])
print(t.to_string(float_format=lambda x: f"{x:.1%}" if x < 1 else f"{x:.0f}"))

# by country and by category, first window
w = m[(m.lag_days >= 14) & (m.lag_days <= 274)].nid.unique()
o = ev[ev["pub"] + pd.Timedelta(days=274) <= OBS_END].copy(); o["hit"] = o.nid.isin(w)
print("\nby country (0.5-9 months):"); print(o.pivot_table(index="country", columns="kind", values="hit", aggfunc="mean").round(3).to_string())
top = o[o.kind == "no_winner"]["div"].value_counts().head(8).index
print("\nby CPV division (0.5-9 months), no_winner vs winner:")
print(o[o["div"].isin(top)].pivot_table(index="div", columns="kind", values="hit", aggfunc=["mean", "count"]).round(3).to_string())
lag = m[m.nid.isin(ev[ev.kind == "no_winner"].nid) & (m.lag_days >= 14)].sort_values("lag_days").drop_duplicates("nid")
print("\nno_winner -> first re-run, months:", (lag.lag_days / 30.44).describe(percentiles=[.25, .5, .75]).round(1).to_dict())
cases = lag[lag.lag_days <= 274].merge(ev[["nid", "buyer", "country", "title"]], on="nid")
cases.sort_values("sim", ascending=False).drop_duplicates("buyer").head(12)[
    ["country", "buyer", "nid", "pub", "title", "call", "cpub", "ctitle", "lag_days"]].to_csv("cancel_cases.csv", index=False)
o.drop(columns=["tok"]).to_parquet("cancel_events.parquet")

print("\nheld-out by time (0.5-9 months):")
o["half"]=np.where(o["pub"]<"2024-08-01","Nov23-Jul24","Aug24-Jun25")
print(o.pivot_table(index="half",columns="kind",values="hit",aggfunc="mean").round(3).to_string())
