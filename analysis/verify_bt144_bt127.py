"""Independent re-check of two claims added in a0b7892, using the SAME matching as cancel_test.py:
same buyer + same CPV division + similar title (Jaccard >= 0.4 and >= 2 shared words), calls for competition only.

A) BT-144 (reason no winner was chosen): 0.5-9 month re-run rate per reason, vs awarded procedures.
B) PIN BT-127 (stated planned publication date of the tender): share of PINs whose matching call lands in
   [BT-127 - 7d, BT-127 + 30d], vs 30 placebo shuffles of BT-127 within country and year (same PINs, same buyers).
"""
import json, numpy as np, pandas as pd
exec(open("cancel_test.py").read().split("ev = pd.concat")[0])   # load(), toks(), first_text, norm_name, d
OBS_END = pd.Timestamp("2026-11-27"); CALLS_FROM = pd.Timestamp("2024-06-01")

calls = []
for l in open("raw/calls_nordic_2024_2026.jsonl"):
    r = json.loads(l)
    if r.get("notice-type", "").startswith("cn"):
        calls.append(dict(call=r["publication-number"], cpub=d(r.get("publication-date")), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                          div=(r.get("classification-cpv") or [""])[0][:2], ctok=toks(first_text(r.get("notice-title")))))
c = pd.DataFrame(calls)

def matches(ev):
    m = ev[["nid", "buyer_key", "div", "tok"] + [x for x in ("pub", "planned") if x in ev]].merge(c, on=["buyer_key", "div"])
    keep = [len(a & b) >= 2 and len(a & b) / max(len(a | b), 1) >= 0.4 for a, b in zip(m.tok, m.ctok)]
    return m[pd.Series(keep, index=m.index)]

# ---------- A) BT-144 ----------
rows = []
for l in open("raw/results_bt144.jsonl"):
    r = json.loads(l); s = set(r.get("BT-142-LotResult") or []); why = sorted(set(r.get("BT-144-LotResult") or []))
    rows.append(dict(nid=r["publication-number"], pub=d(r.get("publication-date")), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                     div=(r.get("classification-cpv") or [""])[0][:2], tok=toks(first_text(r.get("notice-title"))),
                     kind="no_winner" if s == {"clos-nw"} else "winner" if s == {"selec-w"} else "other",
                     reason=why[0] if len(why) == 1 else ("mixed" if why else "unstated")))
ev = pd.DataFrame(rows); ev = ev[ev.kind.isin(["no_winner", "winner"]) & ev.buyer_key.notna()]
ev = ev[ev["pub"] + pd.Timedelta(days=274) <= OBS_END]
m = matches(ev); m["lag"] = (m.cpub - m["pub"]).dt.days
hit = set(m[(m.lag >= 14) & (m.lag <= 274)].nid); ev["hit"] = ev.nid.isin(hit)
base = ev[ev.kind == "winner"].hit.mean()
nw = ev[ev.kind == "no_winner"].copy(); nw["half"] = np.where(nw["pub"] < "2024-08-01", "h1", "h2")
print(f"A) overall: no-winner {nw.hit.mean():.1%} (n={len(nw)}) vs awarded {base:.1%} -> {nw.hit.mean()/base:.2f}x")
t = nw.groupby("reason").agg(n=("hit", "size"), hits=("hit", "sum"), rate=("hit", "mean"))
t["h1"] = nw[nw.half == "h1"].groupby("reason").hit.mean(); t["h2"] = nw[nw.half == "h2"].groupby("reason").hit.mean()
t["lift"] = t.rate / base
t["ci95"] = [f"{max(0, p - 1.96*np.sqrt(p*(1-p)/n)):.0%}-{min(1, p + 1.96*np.sqrt(p*(1-p)/n)):.0%}" for p, n in zip(t.rate, t.n)]
print(t.sort_values("rate", ascending=False).to_string(float_format=lambda x: f"{x:.3f}"))

# ---------- B) PIN BT-127 ----------
rows = []
for l in open("raw/pins_bt127.jsonl"):
    r = json.loads(l); pl = d(r.get("BT-127-notice") or r.get("future-notice"))
    rows.append(dict(nid=r["publication-number"], pub=d(r.get("publication-date")), planned=pl, country=first_text(r.get("buyer-country")),
                     buyer_key=norm_name(first_text(r.get("buyer-name"))), div=(r.get("classification-cpv") or [""])[0][:2],
                     tok=toks(first_text(r.get("notice-title")))))
p = pd.DataFrame(rows)
print(f"\nB) pin-only notices: {len(p)}; with a stated BT-127 date: {p.planned.notna().sum()}")
p = p[p.planned.notna() & (p.planned > p["pub"]) & p.buyer_key.notna()]
p = p[(p.planned - pd.Timedelta(days=7) >= CALLS_FROM) & (p.planned + pd.Timedelta(days=30) <= OBS_END)].copy()
mp = matches(p)
mp = mp[mp.cpub > mp["pub"]]
def rate(dates):
    x = mp.merge(pd.DataFrame({"nid": p.nid.values, "D": dates}), on="nid")
    ok = x[(x.cpub >= x.D - pd.Timedelta(days=7)) & (x.cpub <= x.D + pd.Timedelta(days=30))].nid.nunique()
    return ok / len(p)
real = rate(p.planned.values)
p["yr"] = p["pub"].dt.year
pl = []
for s in range(30):
    sh = p.groupby(["country", "yr"]).planned.transform(lambda v: v.sample(frac=1, random_state=s).values)
    sh = np.where(sh > p["pub"], sh, p.planned)            # keep shuffled dates after the PIN itself
    pl.append(rate(pd.to_datetime(sh)))
print(f"observable PINs: {len(p)}; call in [BT-127 -7d, +30d]: {real:.1%}; placebo median {np.median(pl):.1%} "
      f"(p10 {np.percentile(pl,10):.1%}, p90 {np.percentile(pl,90):.1%}) -> {real/np.median(pl):.2f}x")
print("any matching call after the PIN at all:", f"{mp.nid.nunique()/len(p):.1%}")

# held-out: per country and per time half, each with its own placebo (same shuffles)
def rate_sub(mask, dates):
    sub = p[mask]; x = mp.merge(pd.DataFrame({"nid": p.nid.values, "D": dates}), on="nid")
    x = x[x.nid.isin(sub.nid)]
    return x[(x.cpub >= x.D - pd.Timedelta(days=7)) & (x.cpub <= x.D + pd.Timedelta(days=30))].nid.nunique() / max(len(sub), 1)
shuffles = []
for s in range(30):
    sh = p.groupby(["country", "yr"]).planned.transform(lambda v: v.sample(frac=1, random_state=s).values)
    shuffles.append(pd.to_datetime(np.where(sh > p["pub"], sh, p.planned)))
cut = p["pub"].median()
groups = {f"country {k}": (p.country == k) for k in sorted(p.country.dropna().unique())}
groups.update({"first half (PIN before %s)" % cut.date(): p["pub"] < cut, "second half": p["pub"] >= cut})
out = []
for g, mask in groups.items():
    r = rate_sub(mask, p.planned.values); b = np.median([rate_sub(mask, s) for s in shuffles])
    out.append((g, int(mask.sum()), r, b, r / b if b else np.nan)); print(f"  {g:32s} n={int(mask.sum()):5d} real {r:.1%} placebo {b:.1%} lift {r/b:.2f}x")
pd.DataFrame(out, columns=["group", "n", "hit_rate", "placebo_rate", "lift"]).to_csv("results/pin_bt127_heldout_verified.csv", index=False)
t.reset_index().to_csv("results/bt144_rates_verified.csv", index=False)
json.dump(dict(n=int(len(p)), hit_rate=real, placebo_median=float(np.median(pl)), placebo_p10=float(np.percentile(pl, 10)),
               placebo_p90=float(np.percentile(pl, 90)), lift=real / float(np.median(pl)), any_call_after_pin=mp.nid.nunique() / len(p),
               no_winner_rate=float(nw.hit.mean()), awarded_rate=float(base)), open("results/verify_bt144_bt127_summary.json", "w"), indent=1)

# median warning: PIN publication -> matching call, for PINs that hit the stated-date window
x = mp.merge(p[["nid", "planned"]].rename(columns={"planned": "D"}), on="nid")
h = x[(x.cpub >= x.D - pd.Timedelta(days=7)) & (x.cpub <= x.D + pd.Timedelta(days=30))].sort_values("cpub").drop_duplicates("nid")
print(f"hits: {len(h)}; median warning from PIN to call: {((h.cpub - h['pub']).dt.days / 30.44).median():.1f} months")
