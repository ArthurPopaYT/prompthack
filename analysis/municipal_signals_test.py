"""Angle tests on Swedish municipalities (one design for all, so results are comparable).
For each signal: split municipalities into thirds, compare the TARGET tender rate (per 10,000 inhabitants) in the
12 months after the signal was public (Jul 2025 - Jun 2026), and the change vs the 12 months before (Jul 2024 - Jun 2025).
Permutation test (2,000 shuffles of the signal across municipalities) gives the p-value. A CONTROL category of tenders
that the signal should NOT predict guards against "busy municipality" effects.

Signals                                    source                          target tenders
D  long-term debt growth 2022->2024         Kolada N03055 (public mid-2025)  construction (CPV 45/71/44)
E  forecast change in pupils 6-15, 5 yrs    Kolada N02917 (2025)            school-related (titles skola/förskola/gymnasie, CPV 80, 39160000)
F  forecast change in 80+, 10 yrs           Kolada N02842 (2025)            elderly care (CPV 85 + titles äldre/omsorg/särskilt boende/hemtjänst)
G  EU cohesion money per inhabitant,        Kohesio projects starting       construction
   projects starting 2023-2025              2023-2025
H  procurement-staff job ads per 10k inh.   JobTech ads Jul 2024-Jun 2025   all tenders
I  construction project-manager ads per 10k JobTech ads Jul 2024-Jun 2025   construction
"""
import json, re, unicodedata, numpy as np, pandas as pd
RAW = "raw/calls_nordic_2024_2026.jsonl"
k = pd.read_csv("kolada/kolada_sweden.csv", dtype={"muni": str}); k = k[(k.type == "K") & (k.muni != "0000")]
def norm(s): return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower())
name2muni = {norm(t): m for m, t in k.drop_duplicates("muni")[["muni", "title"]].values}
def muni_of(name):
    mm = re.match(r"(?i)^(.+?)\s+(kommun|stad)\b", str(name).strip())
    if not mm: return None
    n = norm(mm.group(1)); return name2muni.get(n) or (name2muni.get(n[:-1]) if n.endswith("s") else None)

rows = []
for l in open(RAW):
    r = json.loads(l)
    if r.get("buyer-country", [None])[0] != "SWE" or not r.get("notice-type", "").startswith("cn"): continue
    bn = r.get("buyer-name") or {}; mu = muni_of(next((v[0] for v in bn.values() if v), None))
    if not mu: continue
    cpvs = r.get("classification-cpv") or [""]; tn = r.get("notice-title") or {}
    title = (tn.get("swe") or tn.get("eng") or next(iter(tn.values()), "")) if isinstance(tn, dict) else ""
    rows.append((r["publication-number"], pd.Timestamp(r["publication-date"][:10]), mu, cpvs[0][:2], " ".join(cpvs), str(title).lower()))
c = pd.DataFrame(rows, columns=["call", "date", "muni", "div", "cpvs", "title"]).drop_duplicates("call")
cat = {
    "construction": c["div"].isin(["45", "71", "44"]),
    "school": c.title.str.contains(r"skola|skolor|förskol|gymnasie|grundskol|elev") | (c["div"] == "80") | c.cpvs.str.contains("3916"),
    "eldercare": (c["div"] == "85") | c.title.str.contains(r"äldre|omsorg|särskilt boende|hemtjänst|vård- och omsorgsboende"),
    "all": pd.Series(True, index=c.index)}
cat["other_non_construction"] = ~cat["construction"]

w = k.pivot_table(index="muni", columns="year", values=["population", "longterm_debt_group_kr_inv", "fc_6_15_change_5y_pct", "fc_80plus_change_10y_pct"])
pop = w["population"][2024]
sig = pd.DataFrame({"pop": pop,
    "D_debt_growth": w["longterm_debt_group_kr_inv"][2024] / w["longterm_debt_group_kr_inv"][2022],
    "E_pupils_forecast": w["fc_6_15_change_5y_pct"][2025], "F_80plus_forecast": w["fc_80plus_change_10y_pct"][2025]})
p = pd.read_csv("kohesio/projects_municipal_se.csv")
p = p[p.start.str[:4].isin(["2023", "2024", "2025"])].copy()
p["eu"] = p.eu_budget.astype(str).str.replace(",", ".").astype(float); p["muni"] = p.beneficiary.map(muni_of)
sig["G_eu_money_per_inh"] = (p.groupby("muni").eu.sum().reindex(sig.index).fillna(0) / pop)
j = pd.read_csv("jobs/ads_2024_2025.csv"); j["muni"] = j.employer.map(muni_of)
for fam, col in [("procurement", "H_procurement_ads"), ("construction_pm", "I_construction_pm_ads")]:
    sig[col] = j[j.family == fam].groupby("muni").id.nunique().reindex(sig.index).fillna(0) / pop * 1e4

TESTS = [("D_debt_growth", "construction", "other_non_construction"), ("E_pupils_forecast", "school", "eldercare"),
         ("F_80plus_forecast", "eldercare", "school"), ("G_eu_money_per_inh", "construction", "other_non_construction"),
         ("H_procurement_ads", "all", None), ("I_construction_pm_ads", "construction", "other_non_construction")]
B0, A0, A1 = "2024-07-01", "2025-07-01", "2026-07-01"
rng = np.random.default_rng(0); out = []
for s, tgt, ctl in TESTS:
    for role, cname in [("target", tgt), ("control", ctl)]:
        if cname is None: continue
        cc = c[cat[cname]]
        d = sig[[s, "pop"]].dropna().copy()
        d["before"] = cc[(cc.date >= B0) & (cc.date < A0)].groupby("muni").size().reindex(d.index).fillna(0) / d["pop"] * 1e4
        d["after"] = cc[(cc.date >= A0) & (cc.date < A1)].groupby("muni").size().reindex(d.index).fillna(0) / d["pop"] * 1e4
        d["did"] = d.after - d.before
        if (d[s] == 0).mean() > 0.34:   # many zeros (ads, EU money): compare any vs none
            d["t"] = np.where(d[s] > 0, "high", "low")
        else:
            d["t"] = pd.qcut(d[s].rank(method="first"), 3, labels=["low", "mid", "high"]).astype(str)
        def st(col, lab): return d.loc[lab == "high", col].mean() - d.loc[lab == "low", col].mean()
        res = dict(signal=s, role=role, tenders=cname, n_high=int((d.t == "high").sum()), n_low=int((d.t == "low").sum()),
                   after_low=d.loc[d.t == "low", "after"].mean(), after_high=d.loc[d.t == "high", "after"].mean())
        for col in ["after", "did"]:
            obs = st(col, d.t.values); perm = [st(col, rng.permutation(d.t.values)) for _ in range(2000)]
            res[f"p_{col}"] = (np.sum(np.abs(perm) >= abs(obs)) + 1) / 2001
        res["did_low"] = d.loc[d.t == "low", "did"].mean(); res["did_high"] = d.loc[d.t == "high", "did"].mean()
        out.append(res)
t = pd.DataFrame(out); pd.set_option("display.width", 250)
print(f"{len(c)} Swedish municipal calls; rates = calls per 10,000 inhabitants per 12 months")
print(t.to_string(index=False, float_format=lambda x: f"{x:.3f}"))
t.to_csv("municipal_signals_results.csv", index=False)
