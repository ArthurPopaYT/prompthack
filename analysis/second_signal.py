"""Second signal: do renewal options / framework type change WHEN the re-tender comes?
Same matching + placebo method as retender_match.py (reads retender_matches.parquet)."""
import pandas as pd, numpy as np
a = pd.read_parquet("awards_parsed_rarity.parquet")
m = pd.read_parquet("retender_matches.parquet")
a = a[(a.predicted_end < "2040") & (a.predicted_end > a.published + pd.DateOffset(months=6))].copy()
a["q"] = a.published.dt.to_period("Q").astype(str)
a["placebo_end"] = a.groupby(["country", "q"]).predicted_end.transform(
    lambda s: s.sample(frac=1, random_state=1).values)
a["cdiv"] = a.cpv.str[:2]
a["ren"] = pd.to_numeric(a.renewals, errors="coerce")
OBS_LO, OBS_HI = pd.Timestamp("2024-06-01"), pd.Timestamp("2026-11-27")

def rate(sub, endcol, ks):
    mm = m.merge(sub[["award", endcol]].rename(columns={endcol: "E"}), on="award")
    mm["k"] = np.floor((mm.call_published - mm.E).dt.days / 30.44).astype(int)
    hits = mm.drop_duplicates(["award", "k"]).groupby("k").award.nunique()
    n = h = 0
    for k in ks:
        s = sub[endcol] + pd.DateOffset(months=k)
        obs = (s >= OBS_LO) & (s + pd.DateOffset(months=1) <= OBS_HI) & (s > sub.published + pd.Timedelta(days=60))
        n += int(obs.sum()); h += int(hits.get(k, 0))
    return h, n

NEAR, FAR = range(-6, 6), list(range(-30, -12)) + list(range(6, 13))
def lift(sub, ks):
    h, n = rate(sub, "predicted_end", ks); h2, n2 = rate(sub, "placebo_end", ks)
    r, r2 = h / max(n, 1), h2 / max(n2, 1)
    return round(r / r2, 2) if r2 else np.nan, h

groups = {
    "no renewal option (0)": a.ren == 0,
    "has renewal option (1+)": a.ren >= 1,
    "renewal not stated": a.ren.isna(),
    "not a framework": a.framework == "none",
    "framework agreement": a.framework.fillna("none") != "none",
}
rows = []
for name, mask in groups.items():
    sub = a[mask]; ln, hn = lift(sub, NEAR); lf, hf = lift(sub, FAR)
    rows.append(dict(group=name, awards=len(sub), lift_near=ln, hits_near=hn, lift_far=lf))
# focus: recurring services (66, 79, 71, 60, 90) with vs without renewal option
svc = a.cdiv.isin(["66", "79", "71", "60", "90"])
for name, mask in {"services, no option": svc & (a.ren == 0), "services, option": svc & (a.ren >= 1)}.items():
    sub = a[mask]; ln, hn = lift(sub, NEAR); lf, hf = lift(sub, FAR)
    rows.append(dict(group=name, awards=len(sub), lift_near=ln, hits_near=hn, lift_far=lf))
t = pd.DataFrame(rows); print(t.to_string(index=False)); t.to_csv("second_signal.csv", index=False)

# timing: where does the first matched re-tender land relative to predicted end?
first = m.sort_values("call_published").drop_duplicates("award").merge(a[["award", "ren", "cdiv"]], on="award")
first["mo"] = (first.call_published - first.predicted_end).dt.days / 30.44
first["opt"] = np.where(first.ren >= 1, "option", np.where(first.ren == 0, "no option", "unknown"))
print("\nmonths from predicted end to first re-tender (median, IQR):")
print(first.groupby("opt").mo.describe(percentiles=[.25, .5, .75])[["count", "25%", "50%", "75%"]].round(1))
