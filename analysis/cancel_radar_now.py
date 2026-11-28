"""Live list: Nordic procedures that closed with NO winner (BT-142 = clos-nw on every lot) between May and Nov 2026,
and that the buyer has not re-run yet (no title-matched call after the result). Historical re-run rate: ~22% within
9 months, median 2.3 months after the no-winner notice (cancel_test.py)."""
import json, pandas as pd
exec(open("cancel_test.py").read().split("ev = pd.concat")[0])          # helpers: load, toks, imports
ev = load("raw/results_nordic_2026.jsonl", None)
ev = ev[(ev.kind == "no_winner") & ev.buyer_key.notna()].copy(); ev["div"] = ev.cpv.str[:2]; ev["tok"] = ev.title.map(toks)
calls = []
for l in open("raw/calls_nordic_2024_2026.jsonl"):
    r = json.loads(l)
    if r.get("notice-type", "").startswith("cn"):
        calls.append(dict(cpub=d(r.get("publication-date")), buyer_key=norm_name(first_text(r.get("buyer-name"))),
                          div=(r.get("classification-cpv") or [""])[0][:2], ctok=toks(first_text(r.get("notice-title")))))
c = pd.DataFrame(calls)
m = ev[["nid", "buyer_key", "div", "pub", "tok"]].merge(c, on=["buyer_key", "div"])
m = m[pd.Series([len(a & b) >= 2 and len(a & b) / max(len(a | b), 1) >= 0.4 for a, b in zip(m.tok, m.ctok)], index=m.index) & (m.cpub > m["pub"])]
open_ = ev[~ev.nid.isin(m.nid)].copy()
val = {json.loads(l)["publication-number"]: (json.loads(l).get("total-value"), first_text(json.loads(l).get("total-value-cur")))
       for l in open("raw/results_nordic_2026.jsonl")}
open_["value"] = open_.nid.map(lambda x: val.get(x, (None, None))[0]); open_["currency"] = open_.nid.map(lambda x: val.get(x, (None, None))[1])
open_["title_short"] = open_.title.str.split(" – ").str[-1].str[:90]
out = open_.sort_values("pub", ascending=False)[["pub", "country", "buyer", "div", "title_short", "value", "currency", "nid"]]
out.to_csv("cancel_radar_now.csv", index=False)
print(len(ev), "no-winner results May-Nov 2026;", len(m.nid.unique()), "already re-run;", len(out), "open")
print(out.country.value_counts().to_dict())
print(out.head(12).to_string(index=False))
