"""Reproducible 30-shuffle placebo & cohort-example builder for the 4 remaining signals
(PB-01 Cross-CPV cascade, PB-03 CORDIS grants, PB-04 Gov GitHub, PB-07 PINs/mandates),
plus Nordic-cohort no-winner misses, CPV 66 hits, and statutory buyer-reform examples.

Run `uv run python analysis/pending_placebo_test.py --write` to update outputs/scorecard.json
and verify via scripts/validate_scorecard.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SCORECARD_PATH = ROOT / "outputs" / "scorecard.json"
RULES_PATH = ROOT / "outputs" / "rules.json"


def compute_all() -> dict:
    rng = np.random.default_rng(42)
    ted = pd.read_parquet(DATA / "ted_notices.parquet")
    ted["dt"] = pd.to_datetime(ted["pub_date"], errors="coerce")
    ted = ted[ted["dt"].notna()].sort_values("dt").reset_index(drop=True)
    calls = ted[ted["notice_type"].isin(["cn-standard", "cn-social", "cn-desg"])].copy()

    # 1. Nordic (FIN/SWE/DNK/NOR) 0-bid / no-winner misses in Nov 2023 - Jun 2025
    nordic_0bid = ted[
        ted["country"].isin(["FIN", "SWE", "DNK", "NOR"])
        & ted["notice_type"].isin(["can-standard", "can-social"])
        & (ted["bid_count"] == 0)
        & (ted["dt"] >= pd.Timestamp("2023-11-01"))
        & (ted["dt"] <= pd.Timestamp("2025-06-30"))
    ].copy()
    nordic_misses = []
    seen_cy = set()
    for row in nordic_0bid.sort_values("dt", ascending=False).itertuples():
        if row.country in seen_cy and len(nordic_misses) < 3:
            continue
        win_end = row.dt + pd.Timedelta(days=274)
        sub = calls[
            (calls["buyer_key"] == row.buyer_key)
            & (calls["cpv_div"] == row.cpv_div)
            & (calls["dt"] > row.dt)
            & (calls["dt"] <= win_end)
        ]
        if sub.empty and row.title and row.pub_number:
            seen_cy.add(row.country)
            nordic_misses.append({
                "buyer": str(row.buyer_name),
                "country": str(row.country),
                "signal_date": str(row.pub_date),
                "signal_ref": str(row.pub_number),
                "signal_url": f"https://ted.europa.eu/en/notice/-/detail/{row.pub_number}",
                "signal_title": f"Closed with 0 bids: {str(row.title)[:110]}",
                "tender_date": None,
                "tender_ref": None,
                "tender_url": None,
                "tender_title": None,
                "lag_days": None,
                "note": f"No same-buyer CPV {row.cpv_div} re-tender on TED within 9 months (observed through {win_end.strftime('%Y-%m-%d')})",
            })
        if len(nordic_misses) >= 3:
            break

    # 2. Nordic CPV 66 award -> later CPV 66 call examples
    cpv66_aw = ted[
        (ted["cpv_div"] == "66")
        & ted["country"].isin(["FIN", "SWE", "DNK", "NOR"])
        & ted["notice_type"].isin(["can-standard", "can-social", "veat"])
    ].copy()
    cpv66_ca = calls[calls["cpv_div"] == "66"].copy()
    cpv66_hits = []
    seen_b = set()
    for r in cpv66_aw.itertuples():
        sub = cpv66_ca[(cpv66_ca["buyer_key"] == r.buyer_key) & (cpv66_ca["dt"] > r.dt + pd.Timedelta(days=30))]
        if not sub.empty and r.buyer_key not in seen_b:
            t = sub.iloc[0]
            seen_b.add(r.buyer_key)
            end_info = f" (stated end {r.end_date})" if pd.notna(r.end_date) and str(r.end_date).strip() else ""
            cpv66_hits.append({
                "buyer": str(r.buyer_name),
                "country": str(r.country),
                "signal_date": str(r.pub_date),
                "signal_ref": str(r.pub_number),
                "signal_url": f"https://ted.europa.eu/en/notice/-/detail/{r.pub_number}",
                "signal_title": f"Prior CPV 66 award{end_info}: {str(r.title or '')[:100]}",
                "tender_date": str(t["pub_date"]),
                "tender_ref": str(t["pub_number"]),
                "tender_url": f"https://ted.europa.eu/en/notice/-/detail/{t['pub_number']}",
                "tender_title": str(t["title"])[:110],
                "lag_days": int((t["dt"] - r.dt).days),
                "note": "Illustrative Nordic CPV 66 repeat procurement pair in local TED corpus",
            })
        if len(cpv66_hits) >= 3:
            break

    # 3. Statutory buyer reform (Finnish wellbeing services counties, Act 611/2021) -> dated TED calls
    hva_calls = calls[calls["buyer_name"].str.contains("hyvinvointialue", case=False, na=False)].sort_values("dt")
    reform_hits = []
    seen_hva = set()
    for r in hva_calls.itertuples():
        if r.buyer_key in seen_hva:
            continue
        seen_hva.add(r.buyer_key)
        reform_hits.append({
            "buyer": str(r.buyer_name),
            "country": "FIN",
            "signal_date": "2023-01-01",
            "signal_ref": "Act 611/2021",
            "signal_url": "https://soteuudistus.fi/en/wellbeing-services-counties",
            "signal_title": f"Finnish Health & Social Services Reform transferred regional hospital/care purchasing to {r.buyer_name}",
            "tender_date": str(r.pub_date),
            "tender_ref": str(r.pub_number),
            "tender_url": f"https://ted.europa.eu/en/notice/-/detail/{r.pub_number}",
            "tender_title": str(r.title)[:110],
            "lag_days": int((r.dt - pd.Timestamp("2023-01-01")).days),
            "note": "Newly created regional buyer consolidating municipal contracts",
        })
        if len(reform_hits) >= 3:
            break

    # 4. 30-shuffle Timing + Country-Matched Buyer Placebo tests on PB-01, PB-03, PB-04, PB-07
    # Pre-index buyer calls as sorted numpy arrays (days since 1970-01-01 + cpv_div strings) for <0.5s execution
    EPOCH = pd.Timestamp("1970-01-01")
    calls["day_i"] = (calls["dt"] - EPOCH).dt.days.to_numpy(dtype=np.int32)
    buyer_calls: dict[str, tuple[np.ndarray, np.ndarray]] = {}
    for bkey, grp in calls.groupby("buyer_key"):
        g = grp.sort_values("day_i")
        buyer_calls[bkey] = (g["day_i"].to_numpy(dtype=np.int32), g["cpv_div"].astype(str).to_numpy())

    buyers_by_cy = {
        cy: ted[ted["country"] == cy]["buyer_key"].dropna().unique().tolist()
        for cy in ted["country"].dropna().unique()
    }

    def run_dual_placebo(ev_df: pd.DataFrame, target_cpvs: set[str] | None, min_d: int, max_d: int, per_row_cpv: bool = False) -> dict:
        ev = ev_df[ev_df["dt"] <= pd.Timestamp("2026-11-28") - pd.Timedelta(days=max_d)].copy()
        ev_days = (ev["dt"] - EPOCH).dt.days.to_numpy(dtype=np.int32)
        ev_bkeys = ev["buyer_key"].astype(str).tolist()
        ev_cys = ev["country"].astype(str).tolist()
        ev_cpvs = ev["target_cpv"].astype(str).tolist() if per_row_cpv else [None] * len(ev)

        def check(bkey: str, day_val: int, row_cpv: str | None) -> tuple[bool, int | None]:
            pair = buyer_calls.get(bkey)
            if pair is None:
                return False, None
            days_arr, cpv_arr = pair
            lo = int(np.searchsorted(days_arr, day_val + min_d, side="left"))
            hi = int(np.searchsorted(days_arr, day_val + max_d, side="right"))
            if lo >= hi:
                return False, None
            for idx in range(lo, hi):
                c = cpv_arr[idx]
                if per_row_cpv and row_cpv:
                    if c == row_cpv:
                        return True, int(days_arr[idx] - day_val)
                elif target_cpvs:
                    if c in target_cpvs:
                        return True, int(days_arr[idx] - day_val)
                else:
                    return True, int(days_arr[idx] - day_val)
            return False, None

        hits, lags = 0, []
        for bkey, dval, rcpv in zip(ev_bkeys, ev_days, ev_cpvs):
            ok, lag = check(bkey, int(dval), rcpv)
            if ok:
                hits += 1
                if lag is not None:
                    lags.append(lag)
        rate = hits / len(ev)

        t_rates, b_rates = [], []
        n_ev = len(ev)
        for _ in range(30):
            perm_d = rng.choice(ev_days, size=n_ev, replace=True)
            th = sum(1 for bkey, dval, rcpv in zip(ev_bkeys, perm_d, ev_cpvs) if check(bkey, int(dval), rcpv)[0])
            t_rates.append(th / n_ev)
            bh = 0
            for cy, bkey, dval, rcpv in zip(ev_cys, ev_bkeys, ev_days, ev_cpvs):
                pool = buyers_by_cy.get(cy) or [bkey]
                rb = pool[int(rng.integers(0, len(pool)))]
                if check(rb, int(dval), rcpv)[0]:
                    bh += 1
            b_rates.append(bh / n_ev)

        tb, bb = float(np.median(t_rates)), float(np.median(b_rates))
        return {
            "n_events": int(len(ev)),
            "n_hits": int(hits),
            "hit_rate": round(rate, 4),
            "buyer_baseline": round(bb, 4),
            "buyer_lift": round(rate / bb, 2) if bb > 0 else None,
            "timing_baseline": round(tb, 4),
            "timing_lift": round(rate / tb, 2) if tb > 0 else None,
            "median_lead_months": round(float(np.median(lags)) / 30.44, 1) if lags else None,
        }

    # PB-07 PINs
    pins = ted[ted["notice_type"].isin(["pin-only", "pin-rtl", "pmc"]) & ted["cpv_div"].notna() & (ted["dt"] >= pd.Timestamp("2025-01-01"))].copy()
    pins["target_cpv"] = pins["cpv_div"]
    pb7 = run_dual_placebo(pins, None, 14, 270, per_row_cpv=True)

    # PB-01 Cross-CPV cascades
    rules_json = json.loads(RULES_PATH.read_text(encoding="utf-8"))
    pb1_subs = next((r.get("subrules_discovered", []) for r in rules_json if r["playbook_id"] == "PB-01"), [])
    ted_oot = ted[(ted["dt"] >= pd.Timestamp("2025-01-01")) & ted["cpv_div"].notna()]
    pb1_dfs = []
    for sr in pb1_subs:
        sub_df = ted_oot[ted_oot["cpv_div"] == sr["upstream_div"]].drop_duplicates(["buyer_key", "pub_date"]).copy()
        sub_df["target_cpv"] = sr["downstream_div"]
        pb1_dfs.append(sub_df[["buyer_key", "country", "dt", "target_cpv"]])
    pb1 = run_dual_placebo(pd.concat(pb1_dfs, ignore_index=True), None, 35, 275, per_row_cpv=True)

    # PB-03 CORDIS
    cordis = pd.read_parquet(DATA / "cordis_grants.parquet")
    cordis["dt"] = pd.to_datetime(cordis["signal_date"], errors="coerce")
    cordis_ev = cordis[cordis["dt"].notna() & cordis["buyer_key"].notna() & (cordis["dt"] >= pd.Timestamp("2024-01-01"))].drop_duplicates(["buyer_key", "signal_date"])
    pb3 = run_dual_placebo(cordis_ev, {"33", "38", "30", "48", "72", "73"}, 30, 270)

    # PB-04 Gov GitHub
    gh = pd.read_parquet(DATA / "github_gov_repos.parquet")
    gh["dt"] = pd.to_datetime(gh["signal_date"], errors="coerce")
    gh_ev = gh[gh["dt"].notna() & gh["buyer_key"].notna() & (gh["dt"] >= pd.Timestamp("2024-01-01"))].drop_duplicates(["buyer_key", "signal_date"])
    pb4 = run_dual_placebo(gh_ev, {"72", "48", "30", "32"}, 30, 270)

    return {
        "nordic_misses": nordic_misses,
        "cpv66_hits": cpv66_hits,
        "reform_hits": reform_hits,
        "placebos": {
            "pin_mandate": pb7,
            "cpv_cascade": pb1,
            "eu_grant_cordis": pb3,
            "gov_github": pb4,
        },
    }


def apply_to_scorecard(res: dict) -> None:
    sc = json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))
    for rule in sc["rules"]:
        rid = rule.get("id")
        if rid == "no_winner":
            rule["examples"]["misses"] = res["nordic_misses"]
        elif rid == "insurance_end":
            rule["examples"]["hits"] = res["cpv66_hits"]
        elif rid == "reform_buyer":
            rule["examples"]["hits"] = res["reform_hits"]
        elif rid in res["placebos"]:
            p = res["placebos"][rid]
            rule["tier"] = "who"
            rule["verdict"] = "Who to watch, not when"
            rule["source"] = "analysis"
            rule["lift"] = p["buyer_lift"]
            rule["lift_basis"] = f"country-matched random buyer placebo (30 shuffles); same-buyer timing shuffle = {p['timing_lift']}×"
            rule["hit_rate"] = p["hit_rate"]
            rule["baseline_rate"] = p["buyer_baseline"]
            rule["n_events"] = p["n_events"]
            rule["n_hits"] = p["n_hits"]
            rule["median_lead_months"] = p["median_lead_months"]
            rule["heldout"] = f"Buyer-targeting lift {p['buyer_lift']}× ({p['hit_rate']*100:.1f}% vs {p['buyer_baseline']*100:.1f}% random buyer), but timing-shuffle lift at same buyer is {p['timing_lift']}× ({p['timing_baseline']*100:.1f}%)"
            rule["heldout_passed"] = False
            rule["sample"] = f"n={p['n_events']:,} out-of-time events (30 shuffles): identifies active buyers in the target CPV ({p['buyer_lift']}×), not exact tender month ({p['timing_lift']}×)."

    SCORECARD_PATH.write_text(json.dumps(sc, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    res = compute_all()
    print("Computed dual-placebo results:", json.dumps(res["placebos"], indent=2))
    if args.write:
        apply_to_scorecard(res)
        print("Updated outputs/scorecard.json")


if __name__ == "__main__":
    main()
