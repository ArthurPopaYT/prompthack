"""Angle test: do Swedish municipalities that are growing (investment, zoning, population) put out
more construction-related tenders afterwards?

Signals (Kolada, public statistics, published the spring/summer after the year they describe):
  A  investment growth   = investment spending per inhabitant 2024 / mean 2021-2023   (public ~mid-2025)
  B  zoning              = homes zoned in the previous two years per 1000 inhabitants, 2023 value (public ~mid-2024)
  C  population growth   = population 2024 / population 2021 - 1                    (public early 2025)
Outcome: TED calls for competition (cn-*) by "<name> kommun" / "<name> stad", per 10,000 inhabitants,
  construction-related = CPV 45 (works), 71 (architecture/engineering), 44 (building materials/structures),
  control       = everything else (if the signal also predicts unrelated tenders, it is just "busy buyer").
Tests:
  - tercile comparison of the rate in the 12 months after the signal was public;
  - difference-in-differences: after-rate minus before-rate (removes municipalities that always tender a lot);
  - permutation test: shuffle the signal across municipalities 2,000 times -> p-value (the placebo analogue).
"""
import json, re, unicodedata, numpy as np, pandas as pd
RAW = "raw/calls_nordic_2024_2026.jsonl"
k = pd.read_csv("kolada/kolada_sweden.csv", dtype={"muni": str})
k = k[(k.type == "K") & (k.muni != "0000")]

def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z]", "", s)

name2muni = {norm(t): m for m, t in k.drop_duplicates("muni")[["muni", "title"]].values}
def muni_of(buyer):
    b = str(buyer).strip()
    m = re.match(r"(?i)^(.+?)\s+(kommun|stad)\b", b)
    if not m: return None
    n = norm(m.group(1))
    return name2muni.get(n) or (name2muni.get(n[:-1]) if n.endswith("s") else None)

rows = []
for l in open(RAW):
    r = json.loads(l)
    if r.get("buyer-country", [None])[0] != "SWE" or not r.get("notice-type", "").startswith("cn"): continue
    bn = r.get("buyer-name") or {}
    bname = next((v[0] for v in bn.values() if v), None) if isinstance(bn, dict) else None
    mu = muni_of(bname)
    if not mu: continue
    cpv = (r.get("classification-cpv") or [""])[0][:2]
    rows.append((r["publication-number"], pd.Timestamp(r["publication-date"][:10]), mu, cpv))
c = pd.DataFrame(rows, columns=["call", "date", "muni", "div"]).drop_duplicates("call")
c["construction"] = c["div"].isin(["45", "71", "44"])
print(f"Swedish municipal calls matched: {len(c)} from {c.muni.nunique()} of {k.muni.nunique()} municipalities")

w = k.pivot_table(index="muni", columns="year", values=["invest_total_kr_inv", "population", "zoned_homes_per_1000"])
sig = pd.DataFrame({
    "A_invest_growth": w["invest_total_kr_inv"][2024] / w["invest_total_kr_inv"][[2021, 2022, 2023]].mean(axis=1),
    "B_zoning": w["zoned_homes_per_1000"][2023],
    "C_pop_growth": w["population"][2024] / w["population"][2021] - 1,
    "pop": w["population"][2024]}).dropna()

# windows: "before" = 12 months before the signal was public, "after" = the 12 months after it
WIN = {"A_invest_growth": ("2024-07-01", "2025-07-01", "2026-07-01"),
       "B_zoning":        ("2024-07-01", "2025-07-01", "2026-07-01"),   # zoning: level signal, same windows
       "C_pop_growth":    ("2024-07-01", "2025-07-01", "2026-07-01")}
rng = np.random.default_rng(0)
out = []
for s, (b0, a0, a1) in WIN.items():
    for label, mask in [("construction", c.construction), ("control (other CPV)", ~c.construction)]:
        cc = c[mask]
        before = cc[(cc.date >= b0) & (cc.date < a0)].groupby("muni").size()
        after = cc[(cc.date >= a0) & (cc.date < a1)].groupby("muni").size()
        d = sig[[s, "pop"]].copy()
        d["before"] = before.reindex(d.index).fillna(0) / d["pop"] * 1e4
        d["after"] = after.reindex(d.index).fillna(0) / d["pop"] * 1e4
        d["did"] = d.after - d.before
        d["t"] = pd.qcut(d[s].rank(method="first"), 3, labels=["low", "mid", "high"])
        g = d.groupby("t", observed=True)[["after", "did"]].mean()
        stat = lambda x: d.loc[x == "high", "did"].mean() - d.loc[x == "low", "did"].mean()
        obs = stat(d.t)
        perm = [stat(pd.Series(rng.permutation(d.t.values), index=d.index)) for _ in range(2000)]
        p = (np.sum(np.abs(perm) >= abs(obs)) + 1) / 2001
        statl = lambda x: d.loc[x == "high", "after"].mean() - d.loc[x == "low", "after"].mean()
        obsl = statl(d.t); perml = [statl(pd.Series(rng.permutation(d.t.values), index=d.index)) for _ in range(2000)]
        pl = (np.sum(np.abs(perml) >= abs(obsl)) + 1) / 2001
        out.append(dict(signal=s, outcome=label, n=len(d),
                        after_low=g.loc["low", "after"], after_high=g.loc["high", "after"], p_level=pl,
                        did_low=g.loc["low", "did"], did_high=g.loc["high", "did"], p_did=p))
t = pd.DataFrame(out)
pd.set_option("display.width", 200)
print("\nRates are TED calls per 10,000 inhabitants in 12 months; did = after minus before.")
print(t.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
t.to_csv("budget_growth_results.csv", index=False)
