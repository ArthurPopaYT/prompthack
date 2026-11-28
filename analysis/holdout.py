"""Held-out test: choose the best CPV division on one half, score it on the other half.
Split A = by award publication date; split B = by country. Lift is the median over 20 placebo seeds."""
exec(open("second_signal.py").read().split("groups = {")[0])
import numpy as np
base = a.copy()
DIVS = ["66", "79", "71", "60", "72", "90", "33", "45"]

def seeded_lift(sub, seeds=range(1, 21)):
    out, hits = [], 0
    for sd in seeds:
        s = sub.copy()
        s["placebo_end"] = s.groupby(["country", "q"]).predicted_end.transform(
            lambda x: x.sample(frac=1, random_state=sd).values)
        l, hits = lift(s, NEAR); out.append(l)
    return round(float(np.nanmedian(out)), 2), hits

def table(sub):
    return {d: seeded_lift(sub[sub.cdiv == d]) for d in DIVS}

splits = {
    "time": (base.published < "2024-05-01", base.published >= "2024-05-01",
             "pick on awards Nov 2023-Apr 2024, test on May-Dec 2024"),
    "country": (base.country.isin(["SWE", "FIN"]), base.country.isin(["DNK", "NOR"]),
                "pick on Sweden+Finland, test on Denmark+Norway"),
}
for name, (tr, te, desc) in splits.items():
    T, S = table(base[tr]), table(base[te])
    best = max(T, key=lambda d: (T[d][0] if T[d][1] >= 5 else -1))
    print(f"\n== split by {name}: {desc}")
    print(f"{'div':4s} {'pick-half lift (hits)':>24s} {'test-half lift (hits)':>24s}")
    for d in DIVS:
        print(f"{d:4s} {str(T[d]):>24s} {str(S[d]):>24s}{'   <- picked' if d == best else ''}")
    rank = sorted(S, key=lambda d: -(S[d][0] if not np.isnan(S[d][0]) else -9)).index(best) + 1
    print(f"picked {best}; on the test half it ranks {rank} of {len(DIVS)}")
