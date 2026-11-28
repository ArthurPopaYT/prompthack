"""If a contract has a renewal option, does the re-tender cluster around end + option period instead?"""
exec(open("second_signal.py").read().split("groups = {")[0])
svc = a.cdiv.isin(["66","79","71","60","90"])
for label, mask in {"services w/ option": svc & (a.ren>=1), "all w/ option": a.ren>=1, "services no option": svc&(a.ren==0)}.items():
    base = a[mask].copy()
    for sh in [0, 6, 12, 24]:
        sub = base.copy()
        sub["predicted_end"] = sub.predicted_end + pd.DateOffset(months=sh)
        sub["placebo_end"] = sub.placebo_end + pd.DateOffset(months=sh)
        l, h = lift(sub, NEAR)
        print(f"{label:20s} shift +{sh:2d}m  lift±6m {l}  hits {h}")
