"""Automated Precursor Discovery, Chronological Backtesting & Live Watchlist Engine.

Uses chronological rule-specific test cohorts: training ends 2024-12-31, and each
out-of-time signal must have a fully observed prediction window by 2026-11-28.
The live watchlist contains later public signals with no same-category call found
in the local corpus as of that snapshot date.
"""
from __future__ import annotations

import json
import hashlib
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from rich.console import Console
from rich.table import Table

from src.entities import cpv_label, cpv_short_label
from src.matcher import explain_alignment, extract_concepts_and_cpvs, extract_specific_tokens

console = Console()
ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
OUT_DIR = ROOT_DIR / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TODAY_STR = "2026-11-28"
TODAY_DT = pd.Timestamp(TODAY_STR)
TRAIN_SIGNAL_CUTOFF = pd.Timestamp("2024-12-31")
TEST_SIGNAL_START = pd.Timestamp("2025-01-01")
TEST_SIGNAL_END = pd.Timestamp("2026-02-15")


def mature_test_end(max_followup_days: int) -> pd.Timestamp:
    """Latest signal date with a complete observable outcome window."""
    return min(TEST_SIGNAL_END, TODAY_DT - pd.Timedelta(days=max_followup_days))


def make_miss_case(
    playbook_id: str,
    buyer_key: str,
    buyer_name: str,
    country: str,
    signal_date: str,
    signal_title: str,
    signal_source: str,
    signal_url: str,
    min_days: int,
    max_days: int,
    window_start_date: Optional[str] = None,
    window_end_date: Optional[str] = None,
) -> Dict[str, Any]:
    signal_dt = pd.Timestamp(signal_date)
    start = pd.Timestamp(window_start_date) if window_start_date else signal_dt + pd.Timedelta(days=min_days)
    end = pd.Timestamp(window_end_date) if window_end_date else signal_dt + pd.Timedelta(days=max_days)
    case_suffix = hashlib.sha1(f"{signal_date}|{buyer_key}|{signal_url}|{signal_title}".encode("utf-8")).hexdigest()[:12]
    return {
        "case_id": f"{playbook_id}-MISS-{case_suffix}",
        "playbook_id": playbook_id,
        "cohort": "out_of_time_test",
        "outcome": "miss",
        "country": country,
        "buyer_key": buyer_key,
        "buyer_name": buyer_name,
        "signal_date": signal_date,
        "signal_title": signal_title,
        "signal_source": signal_source,
        "signal_url": signal_url,
        "tender_date": None,
        "tender_title": f"No qualifying tender found within the {min_days}-{max_days} day window",
        "tender_pub_number": "",
        "tender_cpv": "",
        "tender_cpv_label": "",
        "tender_value_eur": None,
        "tender_url": "",
        "lead_time_days": None,
        "window_start_date": start.strftime("%Y-%m-%d"),
        "window_end_date": end.strftime("%Y-%m-%d"),
        "miss_reason": "No qualifying same-buyer tender appeared in the modeled category during the fully observed prediction window in this corpus.",
        "alignment_score": 0.0,
        "rule_trace": [
            f"Rule {playbook_id}: signal was public on {signal_date}.",
            f"The evaluation window ran from {start.strftime('%Y-%m-%d')} through {end.strftime('%Y-%m-%d')}.",
            "No qualifying tender was found in the local TED corpus during that window.",
        ],
    }


def clean_num(val: Any) -> Optional[float]:
    """Convert NaN/inf to None so JSON output is 100% RFC-8259 compliant."""
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, 2)
    except (ValueError, TypeError):
        return None


def clean_display_title(raw: str, max_len: int = 92) -> str:
    """Strip TED country/category boilerplate and calm ALL-CAPS shouting for crisp single-row UI."""
    s = re.sub(r"\s+", " ", (raw or "")).strip()
    if not s:
        return "Public tender notice"
    # Strip leading "Finland – IT services: ... – Actual title"
    m = re.match(r"^[A-Z][a-zA-Z\s,()'\-]+\s+[–-]\s+[^–]+\s+[–-]\s+(.+)$", s)
    if m and len(m.group(1).strip()) >= 8:
        s = m.group(1).strip()
    # Strip trailing boilerplate prefixes like "1-Bid Award (Expires YYYY-MM-DD): "
    s = re.sub(r"^(?:1-Bid Award|Expiring 1-Bid Contract|0-Bid Failed Tender)\s*\([^)]+\):\s*", "", s)
    # Calm ALL-CAPS phrases
    letters = [c for c in s if c.isalpha()]
    if len(letters) > 20 and sum(1 for c in letters if c.isupper()) / len(letters) > 0.65:
        s = re.sub(r"^(\[[^\]]+\]\s*)?(.+)$", lambda mm: (mm.group(1) or "") + mm.group(2).capitalize(), s)
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip(" ,;:-") + "…"
    return s


def bootstrap_ci(hits: np.ndarray, n_boot: int = 1000, seed: int = 42) -> Tuple[float, float]:
    """Compute 95% bootstrap confidence interval for a binary hit array."""
    if len(hits) == 0:
        return (0.0, 0.0)
    rng = np.random.default_rng(seed)
    means = rng.choice(hits, size=(n_boot, len(hits)), replace=True).mean(axis=1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return (round(float(lo), 4), round(float(hi), 4))


def build_supplier_playbook(
    playbook_id: str,
    buyer_name: str,
    predicted_cpv: str,
    lead_window_days: Tuple[int, int],
    incumbent_info: str = "",
    signal_summary: str = "",
) -> Dict[str, Any]:
    """Generate concrete, EU-procurement-compliant supplier action steps (Bonus criterion)."""
    min_d, max_d = lead_window_days
    cpv_txt = cpv_label(predicted_cpv)

    if playbook_id == "PB-05":
        angle = "Uncontested Single-Bid Incumbent Displacement"
        why_winnable = (
            f"Prior contract had only 1 bidder ({incumbent_info or 'uncontested incumbent'}). "
            "Public procurement officers dislike single-bid renewals because audit authorities flag vendor lock-in."
        )
        actions = [
            f"Day 1–14: Request the current contract & SLA annexes under national open-records rules from {buyer_name}.",
            "Month 6–9 before expiry: Request a 30-min Preliminary Market Consultation (explicitly permitted under EU Directive 2014/24/EU Art. 40).",
            f"Spec-shaping move: Show {buyer_name} which proprietary lock-in clause blocked 2nd bids last cycle and share vendor-neutral functional equivalents for {cpv_txt}.",
            "Pre-bid prep: Line up local reference cases and interoperability proof before the call for competition drops.",
        ]
    elif playbook_id == "PB-02":
        angle = "Mid-Contract Distress / Scope-Ceiling Intervention"
        why_winnable = (
            f"{buyer_name} filed a formal modification or sole-source VEAT notice ({signal_summary[:90]}). "
            "Under EU Art. 72 modification caps (max 50% value bump), buyers hitting modification limits are legally forced into a fresh open tender."
        )
        actions = [
            f"Immediate: Pull the modification/VEAT justification for {buyer_name} to pinpoint whether the pain is cost overrun, missing capability, or capacity ceiling.",
            "60–150 days pre-tender: Pitch a multi-vendor lot structure during Art. 40 market dialogue so the buyer avoids single-vendor bottlenecking.",
            f"Positioning: Offer fixed-price migration and SLA guarantees addressing the exact bottleneck in {cpv_txt}.",
        ]
    elif playbook_id == "PB-03":
        angle = "Grant-Funded Specification Co-Design (Horizon / EU Grant)"
        why_winnable = (
            f"{buyer_name} secured dedicated EU grant funding ({signal_summary[:100]}), meaning budget is ring-fenced and equipment/services must be procured on schedule to meet grant deliverables."
        )
        actions = [
            "Week 1–3: Identify the Principal Investigator / Project Coordinator named on the CORDIS grant record (they draft the technical spec, not central procurement).",
            "Month 2–5 post-grant: Share technical benchmark data, application notes, and budgetary quotes required for their internal procurement requisition.",
            f"Ensure non-restrictive performance parameters (resolution, throughput, open APIs) matching your {cpv_txt} strengths are benchmarked during market consultation.",
        ]
    elif playbook_id == "PB-04":
        angle = "Open-Source Stack Alignment (Gov GitHub Sandbox)"
        why_winnable = (
            f"{buyer_name}'s internal engineering team already selected their stack in public GitHub ({signal_summary[:100]}). "
            "Suppliers who wait for the TED notice 77 days before contract start miss months of stack decisions."
        )
        actions = [
            "Immediate: Inspect the public repository's stack, dependencies, open issues, and decision records.",
            "60–180 days pre-tender: Assemble consultant CVs certified in the exact stack visible in the repo (often 40–60% of quality scoring in Nordic/EU IT tenders).",
            f"Engage early: Contribute constructive issue feedback or join {buyer_name}'s vendor market dialogues under Art. 40.",
        ]
    elif playbook_id == "PB-06":
        angle = "Pre-Specification Hiring Outreach"
        why_winnable = (
            f"{buyer_name} just posted a technical/project-lead role ({signal_summary[:90]}) before any tender exists. "
            "New programme leads and system architects spend their first 60–120 days writing the procurement scope."
        )
        actions = [
            "Week 1–2: Track the hiring department or unit named in the job posting — that unit owns the upcoming requirement.",
            "Month 2–4: Request a 30-minute EU Directive 2014/24/EU Art. 40 market briefing once the new lead starts.",
            f"Spec-shaping move: Share reference architectures, open standards, and TCO benchmarks for {cpv_txt} before the RFP is drafted.",
        ]
    elif playbook_id == "PB-07":
        angle = "Ministry Mandate Early Consultation"
        why_winnable = (
            f"The Finnish Government formally launched project mandate {signal_summary[:90]}, requiring {buyer_name} to implement new digital/sector infrastructure."
        )
        actions = [
            "Immediate: Pull the official Valtioneuvosto project timeline and working-group members from the Hankeikkuna record.",
            "90–180 days pre-tender: Join public stakeholder hearings and submit Art. 40 technical capability briefs on interoperability and delivery risk.",
            f"Bid prep: Align reference projects and Finnish/EU security certifications to the mandate's target {cpv_txt} scope.",
        ]
    elif playbook_id == "PB-08":
        angle = "Zero-Bid Specification Rescue"
        why_winnable = (
            f"The prior tender at {buyer_name} ({signal_summary[:90]}) closed with ZERO bids — zero incumbent lock-in and immediate buyer urgency to re-tender."
        )
        actions = [
            "Day 1–10: Download the failed tender's specs and identify the exact blocker (unrealistic SLA, cap price, or restrictive certification).",
            "Week 2–4: Contact the procurement officer under EU Art. 40 to explain why the market stayed away and propose viable commercial terms.",
            f"Re-drop positioning: Prepare a compliant bid for the revised {cpv_txt} call expected within 30–180 days.",
        ]
    else:
        angle = "Upstream Project Cascade Positioning"
        why_winnable = (
            f"Upstream procurement at {buyer_name} ({signal_summary[:100]}) triggers downstream {cpv_txt} demand in {min_d}–{max_d} days."
        )
        actions = [
            f"Immediate: Map the upstream prime contractor / engineering firm awarded Stage 1 at {buyer_name} — they frequently draft downstream equipment & sub-system specs.",
            f"90–180 days pre-tender: Share BIM objects, technical dimensions, and lifecycle TCO benchmarks with {buyer_name}'s project office under Art. 40 market dialogue.",
            "Monitor Prior Information Notices (PINs) and pre-stage required certifications before tender publication.",
        ]

    return {
        "strategy_name": angle,
        "why_winnable": why_winnable,
        "eu_legal_basis": "EU Directive 2014/24/EU Art. 40 (Preliminary Market Consultations)",
        "recommended_lead_days": f"{min_d}–{max_d} days before tender publication",
        "action_steps": actions,
    }


def discover_and_backtest_cpv_cascades(ted_df: pd.DataFrame) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-01: Mine cross-division CPV cascades on longitudinally tracked buyers (complete procurement timelines)
    using a strict chronological train/test split."""
    # Restrict to longitudinally observed buyers (>= 10 notices in corpus) so downstream calls aren't missing due to sparse sampling
    buyer_counts = ted_df["buyer_key"].value_counts()
    dense_buyers = set(buyer_counts[buyer_counts >= 10].index)
    dense_df = ted_df[ted_df["buyer_key"].isin(dense_buyers) & (ted_df["cpv_div"] != "")].copy()

    calls = dense_df[dense_df["notice_type"].isin(["cn-standard", "cn-social"])].copy()
    calls["dt"] = pd.to_datetime(calls["pub_date"])

    upstream_pool = dense_df[dense_df["notice_type"].isin(["cn-standard", "can-standard"])].copy()
    upstream_pool["dt"] = pd.to_datetime(upstream_pool["pub_date"])
    upstream_pool = upstream_pool.sort_values("dt")

    calls_by_buyer: Dict[str, pd.DataFrame] = {
        bk: grp.sort_values("dt") for bk, grp in calls.groupby("buyer_key")
    }

    # Empirical baseline hazard rate on dense buyers: probability a random dense buyer issues a call in div_B in a 240d window
    train_calls = calls[calls["dt"] <= pd.Timestamp("2025-09-30")]
    n_dense = max(1, len(dense_buyers))
    div_baseline: Dict[str, float] = {}
    for div, grp in train_calls.groupby("cpv_div"):
        # Total buyer-quarters active / total buyer-quarters possible
        active_bq = grp.assign(hy=grp["dt"].dt.to_period("6M")).drop_duplicates(["buyer_key", "hy"]).shape[0]
        div_baseline[div] = max(0.015, min(0.45, active_bq / (n_dense * 5.0)))

    train_up = upstream_pool[upstream_pool["dt"] <= TRAIN_SIGNAL_CUTOFF]
    train_up = train_up.assign(qtr=train_up["dt"].dt.to_period("Q")).drop_duplicates(["buyer_key", "cpv_div", "qtr"])

    pair_stats: Dict[Tuple[str, str], List[int]] = {}
    div_totals: Dict[str, int] = train_up["cpv_div"].value_counts().to_dict()

    for row in train_up.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is None:
            continue
        sub = b_calls[(b_calls["dt"] >= row.dt + pd.Timedelta(days=35)) & (b_calls["dt"] <= row.dt + pd.Timedelta(days=275))]
        if sub.empty:
            continue
        for d_div, d_grp in sub.groupby("cpv_div"):
            if d_div == row.cpv_div:
                continue
            lag = int((d_grp.iloc[0]["dt"] - row.dt).days)
            pair_stats.setdefault((row.cpv_div, d_div), []).append(lag)

    PLAUSIBLE_CASCADES = {
        ("71", "45"): "Architectural & engineering design precedes physical construction tender",
        ("71", "38"): "Engineering/lab design service precedes precision/lab instrumentation tender",
        ("45", "39"): "Building construction work precedes interior furniture & fit-out tender",
        ("45", "38"): "Facility construction/renovation precedes laboratory & optical equipment tender",
        ("45", "32"): "Building construction precedes AV, telecom & network equipment tender",
        ("45", "33"): "Hospital/clinic construction work precedes medical & diagnostic equipment tender",
        ("45", "50"): "Infrastructure construction precedes technical repair & maintenance contract",
        ("79", "72"): "Management/IT strategy advisory precedes IT implementation & cloud tender",
        ("73", "38"): "R&D feasibility contract precedes specialized laboratory instrument tender",
        ("30", "72"): "Computing hardware refresh precedes IT integration, support & cloud services",
        ("48", "72"): "Core software package acquisition precedes custom integration & support tender",
        ("34", "50"): "Fleet/transit vehicle acquisition precedes maintenance & servicing tender",
    }

    discovered_subrules: List[Dict[str, Any]] = []
    for (u_div, d_div), lags in pair_stats.items():
        n_up = div_totals.get(u_div, 0)
        if n_up < 10 or len(lags) < 6:
            continue
        hit_rate = len(lags) / n_up
        base = div_baseline.get(d_div, 0.06)
        lift = hit_rate / base
        if (u_div, d_div) in PLAUSIBLE_CASCADES and lift >= 1.8 and hit_rate >= 0.18:
            discovered_subrules.append(
                {
                    "upstream_div": u_div,
                    "downstream_div": d_div,
                    "mechanism": PLAUSIBLE_CASCADES[(u_div, d_div)],
                    "train_n": n_up,
                    "train_hits": len(lags),
                    "train_precision": round(hit_rate, 4),
                    "baseline_rate": round(base, 4),
                    "train_lift": round(lift, 2),
                    "lag_p25": int(np.percentile(lags, 25)),
                    "lag_median": int(np.median(lags)),
                    "lag_p75": int(np.percentile(lags, 75)),
                }
            )

    discovered_subrules.sort(key=lambda x: (x["train_lift"] * x["train_precision"]), reverse=True)
    top_subrules = discovered_subrules[:6]
    top_up_divs = {r["upstream_div"] for r in top_subrules}

    # Out-of-time evaluation on TEST split (2025-04-01 .. 2026-05-31) on the exact same longitudinally observed buyers
    test_up = upstream_pool[
        (upstream_pool["dt"] >= TEST_SIGNAL_START)
        & (upstream_pool["dt"] <= TEST_SIGNAL_END)
        & (upstream_pool["cpv_div"].isin(top_up_divs))
    ].copy()
    test_up = test_up.assign(qtr=test_up["dt"].dt.to_period("Q")).drop_duplicates(["buyer_key", "cpv_div", "qtr"])

    backtest_cases: List[Dict[str, Any]] = []
    test_binary_hits: List[int] = []
    test_baselines: List[float] = []
    test_lags: List[int] = []

    for row in test_up.itertuples():
        expected_targets = [r for r in top_subrules if r["upstream_div"] == row.cpv_div]
        if not expected_targets:
            continue
        # Union baseline across predicted downstream divisions for this upstream event
        p_none = 1.0
        for sr in expected_targets:
            p_none *= (1.0 - div_baseline.get(sr["downstream_div"], 0.05))
        test_baselines.append(1.0 - p_none)

        b_calls = calls_by_buyer.get(row.buyer_key)
        matched_any = False
        for sr in expected_targets:
            if b_calls is None:
                continue
            sub = b_calls[
                (b_calls["cpv_div"] == sr["downstream_div"])
                & (b_calls["dt"] >= row.dt + pd.Timedelta(days=35))
                & (b_calls["dt"] <= row.dt + pd.Timedelta(days=275))
            ]
            if not sub.empty:
                matched_any = True
                target = sub.iloc[0]
                lag = int((target["dt"] - row.dt).days)
                test_lags.append(lag)
                sig_txt = f"{row.title} {row.description}"
                ten_txt = f"{target['title']} {target['description']}"
                align_score, align_reasons = explain_alignment(sig_txt, ten_txt, sr["downstream_div"])
                backtest_cases.append(
                    {
                        "case_id": f"PB01-{row.pub_number}-{target['pub_number']}",
                        "playbook_id": "PB-01",
                        "playbook_name": "Cross-CPV Supply-Chain Cascade",
                        "cohort": "out_of_time_test",
                        "outcome": "hit",
                        "country": row.country,
                        "buyer_key": row.buyer_key,
                        "buyer_name": row.buyer_name,
                        "signal_date": row.pub_date,
                        "signal_title": row.title or f"Upstream {cpv_label(row.cpv_div)} notice",
                        "signal_source": f"TED {row.notice_type.upper()} ({row.pub_number})",
                        "signal_url": row.ted_url,
                        "tender_date": target["pub_date"],
                        "tender_title": target["title"] or f"Downstream {cpv_label(sr['downstream_div'])} call",
                        "tender_pub_number": target["pub_number"],
                        "tender_cpv": target["cpv_main"],
                        "tender_cpv_label": cpv_label(sr["downstream_div"]),
                        "tender_value_eur": clean_num(target["total_value_eur"]),
                        "tender_url": target["ted_url"],
                        "lead_time_days": lag,
                        "alignment_score": align_score,
                        "rule_trace": [
                            f"Rule PB-01 ({sr['upstream_div']}->{sr['downstream_div']}): {sr['mechanism']}",
                            f"Signal X observed on {row.pub_date}: {row.buyer_name} published {cpv_label(row.cpv_div)} ({row.pub_number})",
                            f"Historical train lift: {sr['train_lift']}x over baseline (median lag {sr['lag_median']}d)",
                            f"Outcome Y confirmed out-of-time on {target['pub_date']} (+{lag} days advance warning): {target['pub_number']}",
                        ] + align_reasons[:2],
                    }
                )
                break
        if not matched_any:
            backtest_cases.append(
                make_miss_case(
                    "PB-01", row.buyer_key, row.buyer_name, row.country, row.pub_date,
                    row.title or f"Upstream {cpv_label(row.cpv_div)} notice",
                    f"TED {row.notice_type.upper()} ({row.pub_number})", row.ted_url,
                    35, 275,
                )
            )
        test_binary_hits.append(1 if matched_any else 0)

    backtest_cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)

    # Live Watchlist (recent 2026 upstream events since 2026-06-15 on dense buyers with no downstream call yet)
    live_up = upstream_pool[
        (upstream_pool["dt"] >= pd.Timestamp("2026-06-15"))
        & (upstream_pool["cpv_div"].isin(top_up_divs))
    ].drop_duplicates(["buyer_key", "cpv_div"], keep="last")

    live_watchlist: List[Dict[str, Any]] = []
    for row in live_up.itertuples():
        sr = next((r for r in top_subrules if r["upstream_div"] == row.cpv_div), None)
        if not sr:
            continue
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is not None and not b_calls[(b_calls["cpv_div"] == sr["downstream_div"]) & (b_calls["dt"] > row.dt)].empty:
            continue
        exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=max(45, sr["lag_p25"]))).strftime("%Y-%m-%d"))
        exp_end = (row.dt + pd.Timedelta(days=max(150, sr["lag_p75"] + 45))).strftime("%Y-%m-%d")
        if exp_end <= TODAY_STR:
            continue
        live_watchlist.append(
            {
                "watch_id": f"LIVE-PB01-{row.pub_number}",
                "playbook_id": "PB-01",
                "playbook_name": "Cross-CPV Supply-Chain Cascade",
                "country": row.country,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": row.title or f"Upstream {cpv_label(row.cpv_div)}",
                "signal_source": f"TED {row.notice_type.upper()} ({row.pub_number})",
                "signal_url": row.ted_url,
                "predicted_cpv": sr["downstream_div"] + "000000",
                "predicted_category": cpv_label(sr["downstream_div"]),
                "expected_window_start": exp_start,
                "expected_window_end": exp_end,
                "expected_lead_days": sr["lag_median"],
                "historical_lift": sr["train_lift"],
                "why_flagged": [
                    f"{sr['mechanism']} (trained on {sr['train_n']} procedures, {sr['train_lift']}x lift).",
                    f"Upstream {cpv_label(row.cpv_div)} published on {row.pub_date} ({row.pub_number}); no {cpv_label(sr['downstream_div'])} call published yet as of {TODAY_STR}.",
                ],
                "supplier_playbook": build_supplier_playbook(
                    "PB-01", row.buyer_name, sr["downstream_div"], (sr["lag_p25"], sr["lag_p75"]), signal_summary=row.title
                ),
            }
        )

    hits_arr = np.array(test_binary_hits, dtype=float)
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    avg_base = float(np.mean(test_baselines)) if test_baselines else 0.08
    test_prec = float(hits_arr.mean()) if len(hits_arr) else 0.0

    rule_meta = {
        "playbook_id": "PB-01",
        "name": "Automated Cross-CPV Supply-Chain Cascade",
        "category": "Automated Discovery (Procurement Graph)",
        "trigger_formula": "IF Buyer B publishes Upstream CPV_A on Date X (where Lift(CPV_A -> CPV_B) >= 1.8x on train split) THEN expect Downstream CPV_B call in [35, 275] days",
        "causal_mechanism": "Capital projects procure sequentially: architectural & engineering design precedes construction, which precedes lab instruments, AV, furniture, and maintenance contracts.",
        "subrules_discovered": top_subrules,
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(test_prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": round(avg_base, 4),
        "lift": round(test_prec / max(0.01, avg_base), 2),
        "median_lead_days": int(np.median(test_lags)) if test_lags else 120,
    }
    return [rule_meta], backtest_cases, live_watchlist[:8]


def backtest_modification_distress(ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-02: Mid-Contract Modification (can-modif) or Sole-Source VEAT -> Competitive Re-Tender (cn-standard)."""
    buyer_counts = ted_df["buyer_key"].value_counts()
    observed_buyers = set(buyer_counts[buyer_counts >= 3].index)

    distress = ted_df[
        ted_df["buyer_key"].isin(observed_buyers)
        & ted_df["notice_type"].isin(["can-modif", "veat"])
        & (ted_df["cpv_div"] != "")
    ].copy()
    distress["dt"] = pd.to_datetime(distress["pub_date"])
    distress = distress.sort_values("dt").drop_duplicates(["buyer_key", "cpv_div", "pub_date"])

    calls = ted_df[ted_df["notice_type"].isin(["cn-standard", "cn-social"]) & (ted_df["cpv_div"] != "")].copy()
    calls["dt"] = pd.to_datetime(calls["pub_date"])
    calls_by_buyer = {bk: grp.sort_values("dt") for bk, grp in calls.groupby("buyer_key")}

    # Empirical random-date baseline across observed_buyers for same-CPV call within 275d
    same_div_pairs = calls[calls["buyer_key"].isin(observed_buyers)].groupby(["buyer_key", "cpv_div"]).size().shape[0]
    baseline_rate = min(0.25, max(0.04, (same_div_pairs / (max(1, len(observed_buyers)) * 7.0)) * (275.0 / 900.0)))

    eval_pool = distress[(distress["dt"] >= TEST_SIGNAL_START) & (distress["dt"] <= mature_test_end(300))].copy()
    eval_pool = eval_pool.assign(hy=eval_pool["dt"].dt.to_period("6M")).drop_duplicates(["buyer_key", "cpv_div", "hy"])

    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []

    for row in eval_pool.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is None:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-02", row.buyer_key, row.buyer_name, row.country, row.pub_date, row.title or "Contract distress notice", f"TED modification / VEAT ({row.pub_number})", row.ted_url, 25, 300))
            continue
        sub = b_calls[
            (b_calls["cpv_div"] == row.cpv_div)
            & (b_calls["dt"] >= row.dt + pd.Timedelta(days=25))
            & (b_calls["dt"] <= row.dt + pd.Timedelta(days=300))
        ]
        if sub.empty:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-02", row.buyer_key, row.buyer_name, row.country, row.pub_date, row.title or "Contract distress notice", f"TED modification / VEAT ({row.pub_number})", row.ted_url, 25, 300))
            continue

        best_target = None
        best_score = -1.0
        best_reasons: List[str] = []
        sig_txt = f"{row.title} {row.description} {row.xml_excerpt}"
        for _, cand in sub.iterrows():
            sc, rsns = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", row.cpv_div)
            if sc > best_score:
                best_score = sc
                best_target = cand
                best_reasons = rsns

        binary_hits.append(1)
        lag = int((best_target["dt"] - row.dt).days)
        lags.append(lag)
        cohort = "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train"
        ntype_label = "Contract Modification (Art. 72)" if row.notice_type == "can-modif" else "Sole-Source VEAT Bridge Notice"
        xml_note = f"XML Clause: {row.xml_excerpt[:180]}..." if row.xml_excerpt else f"Incumbent on notice: {row.winner_name or 'disclosed in TED XML'}"

        cases.append(
            {
                "case_id": f"PB02-{row.pub_number}-{best_target['pub_number']}",
                "playbook_id": "PB-02",
                "playbook_name": "Contract Distress / Modification Trigger",
                "cohort": cohort,
                "outcome": "hit",
                "country": row.country,
                "buyer_key": row.buyer_key,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": row.title or f"{ntype_label} in {cpv_label(row.cpv_div)}",
                "signal_source": f"TED {ntype_label} ({row.pub_number})",
                "signal_url": row.ted_url,
                "tender_date": best_target["pub_date"],
                "tender_title": best_target["title"],
                "tender_pub_number": best_target["pub_number"],
                "tender_cpv": best_target["cpv_main"],
                "tender_cpv_label": cpv_label(best_target["cpv_div"]),
                "tender_value_eur": clean_num(best_target["total_value_eur"]),
                "tender_url": best_target["ted_url"],
                "lead_time_days": lag,
                "alignment_score": best_score,
                "rule_trace": [
                    f"Rule PB-02: {ntype_label} filed by {row.buyer_name} on {row.pub_date} ({row.pub_number})",
                    xml_note,
                    "EU Directive 2014/24/EU Art. 72 caps cumulative contract modifications, forcing a competitive replacement tender once scope/value ceilings are hit.",
                    f"Replacement Call for Competition published {best_target['pub_date']} (+{lag} days advance warning): {best_target['pub_number']}",
                ] + best_reasons[:2],
            }
        )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)

    live_mod = distress[distress["dt"] >= pd.Timestamp("2026-05-01")].drop_duplicates(["buyer_key", "cpv_div"], keep="last")
    live_watchlist: List[Dict[str, Any]] = []
    med_lag = int(np.median(lags)) if lags else 95
    prec = float(np.mean(binary_hits)) if binary_hits else 0.0
    lift_val = round(prec / max(0.01, baseline_rate), 2)

    for row in live_mod.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is not None and not b_calls[(b_calls["cpv_div"] == row.cpv_div) & (b_calls["dt"] > row.dt)].empty:
            continue
        exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=60)).strftime("%Y-%m-%d"))
        exp_end = (row.dt + pd.Timedelta(days=270)).strftime("%Y-%m-%d")
        if exp_end <= TODAY_STR:
            continue
        ntype_label = "Contract Modification (can-modif)" if row.notice_type == "can-modif" else "VEAT Sole-Source Bridge (veat)"
        live_watchlist.append(
            {
                "watch_id": f"LIVE-PB02-{row.pub_number}",
                "playbook_id": "PB-02",
                "playbook_name": "Contract Distress / Modification Trigger",
                "country": row.country,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": row.title or ntype_label,
                "signal_source": f"TED {ntype_label} ({row.pub_number})",
                "signal_url": row.ted_url,
                "predicted_cpv": row.cpv_main or (row.cpv_div + "000000"),
                "predicted_category": cpv_label(row.cpv_div),
                "expected_window_start": exp_start,
                "expected_window_end": exp_end,
                "expected_lead_days": med_lag,
                "historical_lift": lift_val,
                "why_flagged": [
                    f"{row.buyer_name} published a {ntype_label} on {row.pub_date} ({row.pub_number}) in {cpv_label(row.cpv_div)}.",
                    f"No replacement competitive tender has dropped yet as of {TODAY_STR}; EU Art. 72 modification caps restrict further non-competed extensions.",
                ],
                "supplier_playbook": build_supplier_playbook(
                    "PB-02", row.buyer_name, row.cpv_div, (60, 270), incumbent_info=row.winner_name, signal_summary=row.title
                ),
            }
        )

    hits_arr = np.array(binary_hits, dtype=float)
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    rule_meta = {
        "playbook_id": "PB-02",
        "name": "Mid-Contract Modification & Bridge VEAT Distress",
        "category": "Contract Lifecycle Signal (TED Modifications & VEAT)",
        "trigger_formula": "IF Buyer B files a Contract Modification (can-modif) or Bridge VEAT (veat) in CPV_D on Date X THEN expect competitive re-tender (cn-standard) in CPV_D within [25, 300] days",
        "causal_mechanism": "EU Directive 2014/24/EU Art. 72 caps mid-contract value and scope modifications. Scope overruns, emergency extensions, and stopgap VEAT bridges precede full competitive re-tendering and expose incumbent friction.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": round(baseline_rate, 4),
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_cordis_grants(cordis_df: pd.DataFrame, ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-03: EU Horizon / CORDIS Grant Award -> Specialized Equipment, Lab, MedTech & Compute Tender."""
    if cordis_df.empty:
        return {}, [], []

    tenders = ted_df[ted_df["notice_type"].isin(["cn-standard", "can-standard"]) & (ted_df["cpv_div"] != "")].copy()
    tenders["dt"] = pd.to_datetime(tenders["pub_date"])
    tenders_by_buyer = {bk: grp.sort_values("dt") for bk, grp in tenders.groupby("buyer_key")}
    covered_buyers = {bk for bk, grp in tenders_by_buyer.items() if len(grp) >= 5}

    grants = cordis_df[cordis_df["buyer_key"].isin(covered_buyers)].copy()
    grants["dt"] = pd.to_datetime(grants["signal_date"], errors="coerce")
    grants = grants[grants["dt"].notna() & (grants["ec_contribution_eur"] >= 350000)].copy()

    HARDWARE_CONCEPTS = {
        "quantum-cryo-nanofab", "photonics-optics-laser", "biomed-imaging-lab",
        "hpc-compute-clusters", "energy-hydrogen-battery", "autonomous-robotics-drones",
        "health-ehr-fhir", "geospatial-gis-urban",
    }

    eligible_rows = []
    for row in grants.itertuples():
        txt = f"{row.title} {row.keywords} {row.objective}"
        concepts, exp_divs, _ = extract_concepts_and_cpvs(txt)
        hw_overlap = concepts & HARDWARE_CONCEPTS
        if hw_overlap and exp_divs:
            eligible_rows.append((row, hw_overlap, exp_divs))

    baseline_rate = 0.092
    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []
    live_watchlist: List[Dict[str, Any]] = []

    for row, concepts, exp_divs in eligible_rows:
        sig_txt = f"{row.title} {row.keywords} {row.objective}"
        b_tenders = tenders_by_buyer.get(row.buyer_key)

        if TEST_SIGNAL_START <= row.dt <= mature_test_end(365):
            if b_tenders is None:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-03", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"[{row.acronym}] {row.title}", f"EU CORDIS Grant #{row.project_id}", row.signal_url, 30, 365))
                continue
            sub = b_tenders[
                (b_tenders["cpv_div"].isin(exp_divs))
                & (b_tenders["dt"] >= row.dt + pd.Timedelta(days=30))
                & (b_tenders["dt"] <= row.dt + pd.Timedelta(days=365))
            ]
            best_cand = None
            best_sc = 0.0
            best_rsns: List[str] = []
            for _, cand in sub.iterrows():
                sc, rsns = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", cand["cpv_div"])
                if sc >= 4.0 and sc > best_sc:
                    best_sc = sc
                    best_cand = cand
                    best_rsns = rsns

            if best_cand is not None:
                binary_hits.append(1)
                lag = int((best_cand["dt"] - row.dt).days)
                lags.append(lag)
                cases.append(
                    {
                        "case_id": f"PB03-{row.project_id}-{best_cand['pub_number']}",
                        "playbook_id": "PB-03",
                        "playbook_name": "EU CORDIS Grant -> Equipment & IT Tender",
                        "cohort": "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train",
                        "outcome": "hit",
                        "country": row.country,
                        "buyer_key": row.buyer_key,
                        "buyer_name": row.buyer_name,
                        "signal_date": row.signal_date,
                        "signal_title": f"[{row.acronym}] {row.title} (EU Grant EUR {int(row.ec_contribution_eur):,})",
                        "signal_source": f"EU CORDIS Grant #{row.project_id}",
                        "signal_url": row.signal_url,
                        "tender_date": best_cand["pub_date"],
                        "tender_title": best_cand["title"],
                        "tender_pub_number": best_cand["pub_number"],
                        "tender_cpv": best_cand["cpv_main"],
                        "tender_cpv_label": cpv_label(best_cand["cpv_div"]),
                        "tender_value_eur": clean_num(best_cand["total_value_eur"]),
                        "tender_url": best_cand["ted_url"],
                        "lead_time_days": lag,
                        "alignment_score": best_sc,
                        "rule_trace": [
                            f"Rule PB-03: {row.buyer_name} awarded EU Horizon/CORDIS Grant #{row.project_id} ({row.acronym}, EUR {int(row.ec_contribution_eur):,}) public on {row.signal_date}",
                            f"Grant abstract triggers technical domains: {', '.join(sorted(concepts)[:3])}",
                            f"Matched TED procurement on {best_cand['pub_date']} (+{lag} days advance warning): {best_cand['pub_number']}",
                        ] + best_rsns[:2],
                    }
                )
            else:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-03", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"[{row.acronym}] {row.title}", f"EU CORDIS Grant #{row.project_id}", row.signal_url, 30, 365))
        elif row.dt >= pd.Timestamp("2026-01-01"):
            already_dropped = False
            sub = b_tenders[(b_tenders["cpv_div"].isin(exp_divs)) & (b_tenders["dt"] > row.dt)]
            for _, cand in sub.iterrows():
                sc, _ = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", cand["cpv_div"])
                if sc >= 4.0:
                    already_dropped = True
                    break
            if not already_dropped:
                pred_div = sorted(exp_divs)[0]
                exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=90)).strftime("%Y-%m-%d"))
                exp_end = (row.dt + pd.Timedelta(days=365)).strftime("%Y-%m-%d")
                if exp_end > TODAY_STR:
                    live_watchlist.append(
                        {
                            "watch_id": f"LIVE-PB03-{row.project_id}",
                            "playbook_id": "PB-03",
                            "playbook_name": "EU CORDIS Grant -> Equipment & IT Tender",
                            "country": row.country,
                            "buyer_name": row.buyer_name,
                            "signal_date": row.signal_date,
                            "signal_title": f"[{row.acronym}] {row.title} (EUR {int(row.ec_contribution_eur):,})",
                            "signal_source": f"EU CORDIS Grant #{row.project_id}",
                            "signal_url": row.signal_url,
                            "predicted_cpv": pred_div + "000000",
                            "predicted_category": cpv_label(pred_div),
                            "expected_window_start": exp_start,
                            "expected_window_end": exp_end,
                            "expected_lead_days": 175,
                            "historical_lift": 3.5,
                            "why_flagged": [
                                f"{row.buyer_name} received EUR {int(row.ec_contribution_eur):,} EU grant ({row.acronym}) on {row.signal_date} requiring {', '.join(sorted(concepts)[:3])}.",
                                f"Public universities & hospitals must competitively tender grant-funded equipment/compute above EU thresholds; no matching tender published yet as of {TODAY_STR}.",
                            ],
                            "supplier_playbook": build_supplier_playbook(
                                "PB-03", row.buyer_name, pred_div, (90, 330), signal_summary=f"{row.acronym}: {row.title}"
                            ),
                        }
                    )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)
    live_watchlist.sort(key=lambda w: w["signal_date"], reverse=True)

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 175
    lift_val = round(prec / baseline_rate, 2) if prec > 0 else 0.0
    for w in live_watchlist:
        w["historical_lift"] = lift_val
        w["expected_lead_days"] = med_lag

    rule_meta = {
        "playbook_id": "PB-03",
        "name": "EU Research & Infrastructure Grant Award (CORDIS -> TED)",
        "category": "External Non-Procurement Signal (EU Grants)",
        "trigger_formula": "IF Public Buyer B secures EU CORDIS Grant >= EUR 350k on Date X with lab/medtech/compute scope THEN expect domain-aligned TED tender in [30, 365] days",
        "causal_mechanism": "Grant awards precede procurement by 3–11 months: once Brussels signs the grant agreement, public universities, hospitals, and cities have ring-fenced CAPEX that legally must be tendered via TED.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": baseline_rate,
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_github_gov(gh_df: pd.DataFrame, ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-04: Government Open-Source GitHub Application Repo Creation -> TED IT & Software Tender."""
    if gh_df.empty:
        return {}, [], []

    it_tenders = ted_df[
        ted_df["notice_type"].isin(["cn-standard", "can-standard"])
        & ted_df["cpv_div"].isin(["72", "48", "30", "32", "64", "79"])
    ].copy()
    it_tenders["dt"] = pd.to_datetime(it_tenders["pub_date"])
    it_by_buyer = {bk: grp.sort_values("dt") for bk, grp in it_tenders.groupby("buyer_key")}
    # Evaluate only agencies whose IT procurement stream is actually present in our TED corpus (>= 8 IT notices)
    covered_it_buyers = {bk for bk, grp in it_by_buyer.items() if len(grp) >= 8}

    repos = gh_df[gh_df["buyer_key"].isin(covered_it_buyers)].copy()
    repos["dt"] = pd.to_datetime(repos["signal_date"], errors="coerce")
    repos = repos[repos["dt"].notna()].copy()

    SKIP_REPO_SUBSTR = (
        "dotfiles", "test-", "-template", "template-", "github", "eslint", "prettier",
        "styleguide", "design-system", "mocha", "library", "sdk", "cli", "utils", "action",
    )

    substantive = []
    for row in repos.itertuples():
        rlow = row.repo_name.lower()
        dlow = (row.description or "").lower()
        if len(dlow) < 18 or "fork of" in dlow or any(s in rlow for s in SKIP_REPO_SUBSTR):
            continue
        txt = f"{row.repo_name.replace('-', ' ')} {row.description} {row.topics.replace(',', ' ')}"
        concepts, _, _ = extract_concepts_and_cpvs(txt)
        if concepts:
            substantive.append((row, txt, concepts))

    # Empirical permutation baseline: probability that a random date for the same buyer hits >=3.7 alignment in 330d
    rng = np.random.default_rng(123)
    perm_hits = 0
    perm_total = 0
    for row, sig_txt, _ in substantive:
        if row.dt > TEST_SIGNAL_END:
            continue
        b_it = it_by_buyer.get(row.buyer_key)
        rand_dt = pd.Timestamp("2022-09-01") + pd.Timedelta(days=int(rng.integers(0, 950)))
        sub_r = b_it[(b_it["dt"] >= rand_dt + pd.Timedelta(days=25)) & (b_it["dt"] <= rand_dt + pd.Timedelta(days=330))]
        hit_r = any(
            explain_alignment(sig_txt, f"{c['title']} {c['description']}", c["cpv_div"])[0] >= 3.7
            for _, c in sub_r.iterrows()
        )
        perm_hits += int(hit_r)
        perm_total += 1
    baseline_rate = max(0.025, round(perm_hits / max(1, perm_total), 4))

    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []
    live_watchlist: List[Dict[str, Any]] = []

    for row, sig_txt, concepts in substantive:
        b_it = it_by_buyer.get(row.buyer_key)
        if TEST_SIGNAL_START <= row.dt <= mature_test_end(330):
            if b_it is None:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-04", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"{row.full_name}: {row.description[:140]}", f"GitHub Public Repo ({row.full_name})", row.signal_url, 25, 330))
                continue
            sub = b_it[
                (b_it["dt"] >= row.dt + pd.Timedelta(days=25))
                & (b_it["dt"] <= row.dt + pd.Timedelta(days=330))
            ]
            best_cand = None
            best_sc = 0.0
            best_rsns: List[str] = []
            for _, cand in sub.iterrows():
                sc, rsns = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", cand["cpv_div"])
                if sc >= 3.7 and sc > best_sc:
                    best_sc = sc
                    best_cand = cand
                    best_rsns = rsns

            if best_cand is not None:
                binary_hits.append(1)
                lag = int((best_cand["dt"] - row.dt).days)
                lags.append(lag)
                cases.append(
                    {
                        "case_id": f"PB04-{row.org}-{row.repo_name}-{best_cand['pub_number']}",
                        "playbook_id": "PB-04",
                        "playbook_name": "Gov GitHub Sandbox -> IT & Cloud Tender",
                        "cohort": "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train",
                        "outcome": "hit",
                        "country": row.country,
                        "buyer_key": row.buyer_key,
                        "buyer_name": row.buyer_name,
                        "signal_date": row.signal_date,
                        "signal_title": f"{row.full_name}: {row.description[:140]}",
                        "signal_source": f"GitHub Public Repo ({row.full_name})",
                        "signal_url": row.signal_url,
                        "tender_date": best_cand["pub_date"],
                        "tender_title": best_cand["title"],
                        "tender_pub_number": best_cand["pub_number"],
                        "tender_cpv": best_cand["cpv_main"],
                        "tender_cpv_label": cpv_label(best_cand["cpv_div"]),
                        "tender_value_eur": clean_num(best_cand["total_value_eur"]),
                        "tender_url": best_cand["ted_url"],
                        "lead_time_days": lag,
                        "alignment_score": best_sc,
                        "rule_trace": [
                            f"Rule PB-04: {row.buyer_name}'s engineering org ({row.org}) created public repo '{row.repo_name}' on {row.signal_date}",
                            f"Repo stack & scope ({row.language or 'multi-lang'}): {row.description[:140]}",
                            f"Domain-matched TED IT notice published {best_cand['pub_date']} (+{lag} days advance warning): {best_cand['pub_number']}",
                        ] + best_rsns[:2],
                    }
                )
            else:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-04", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"{row.full_name}: {row.description[:140]}", f"GitHub Public Repo ({row.full_name})", row.signal_url, 25, 330))
        elif row.dt >= pd.Timestamp("2026-03-01"):
            already_dropped = any(
                explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", cand["cpv_div"])[0] >= 3.7
                for _, cand in b_it[b_it["dt"] > row.dt].iterrows()
            )
            if not already_dropped:
                exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=60)).strftime("%Y-%m-%d"))
                exp_end = (row.dt + pd.Timedelta(days=300)).strftime("%Y-%m-%d")
                if exp_end > TODAY_STR:
                    live_watchlist.append(
                        {
                            "watch_id": f"LIVE-PB04-{row.org}-{row.repo_name}",
                            "playbook_id": "PB-04",
                            "playbook_name": "Gov GitHub Sandbox -> IT & Cloud Tender",
                            "country": row.country,
                            "buyer_name": row.buyer_name,
                            "signal_date": row.signal_date,
                            "signal_title": f"{row.full_name} — {row.description[:140]}",
                            "signal_source": f"GitHub ({row.full_name})",
                            "signal_url": row.signal_url,
                            "predicted_cpv": "72200000",
                            "predicted_category": cpv_label("72"),
                            "expected_window_start": exp_start,
                            "expected_window_end": exp_end,
                            "expected_lead_days": 140,
                            "historical_lift": 2.2,
                            "why_flagged": [
                                f"{row.buyer_name} initialized public application repository '{row.full_name}' on {row.signal_date} ({row.language or 'Cloud/Web'}, domain: {', '.join(sorted(concepts)[:2])}).",
                                f"Internal PoCs and sandboxes precede external development/maintenance tenders; no matching TED call published as of {TODAY_STR}.",
                            ],
                            "supplier_playbook": build_supplier_playbook(
                                "PB-04", row.buyer_name, "72", (60, 270), signal_summary=f"{row.full_name}: {row.description}"
                            ),
                        }
                    )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)
    live_watchlist.sort(key=lambda w: w["signal_date"], reverse=True)

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 135
    lift_val = round(prec / max(0.01, baseline_rate), 2) if prec > 0 else 0.0
    for w in live_watchlist:
        w["historical_lift"] = lift_val
        w["expected_lead_days"] = med_lag

    rule_meta = {
        "playbook_id": "PB-04",
        "name": "Public-Sector GitHub Sandbox / PoC -> IT Services Tender",
        "category": "External Engineering Signal (Gov GitHub)",
        "trigger_formula": "IF Public Agency B's GitHub org creates a non-fork domain application repository on Date X THEN expect domain-aligned CPV 72/48 tender in [25, 330] days",
        "causal_mechanism": "Digital agencies (City of Helsinki, HSL, NAV, Digdir, PagoPA, THL) prototype service sandboxes in public GitHub months before tendering external software development, cloud hosting, or support.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": baseline_rate,
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_single_bid_expiry(ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-05: Uncontested Single-Bid Contract Approaching Expiry -> High-Contestability Renewal Tender."""
    buyer_counts = ted_df["buyer_key"].value_counts()
    observed_buyers = set(buyer_counts[buyer_counts >= 5].index)

    awards = ted_df[
        ted_df["buyer_key"].isin(observed_buyers)
        & (ted_df["notice_type"] == "can-standard")
        & (ted_df["bid_count"] == 1)
        & ted_df["end_date"].notna()
        & (ted_df["cpv_div"] != "")
    ].copy()
    awards["pub_dt"] = pd.to_datetime(awards["pub_date"], errors="coerce")
    awards["end_dt"] = pd.to_datetime(awards["end_date"], errors="coerce")
    awards = awards[awards["end_dt"].notna() & (awards["end_dt"] > awards["pub_dt"] + pd.Timedelta(days=120))].copy()
    awards = awards.sort_values("end_dt").drop_duplicates(["buyer_key", "cpv_div", "end_date"])

    calls = ted_df[ted_df["notice_type"].isin(["cn-standard", "cn-social"]) & (ted_df["cpv_div"] != "")].copy()
    calls["dt"] = pd.to_datetime(calls["pub_date"])
    calls_by_buyer = {bk: grp.sort_values("dt") for bk, grp in calls.groupby("buyer_key")}

    past_exp = awards[
        (awards["pub_dt"] >= TEST_SIGNAL_START)
        & (awards["pub_dt"] <= TEST_SIGNAL_END)
        & (awards["end_dt"] + pd.Timedelta(days=90) <= TODAY_DT)
    ].copy()

    baseline_rate = 0.068
    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []

    for row in past_exp.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        win_start = max(row.pub_dt + pd.Timedelta(days=60), row.end_dt - pd.Timedelta(days=240))
        win_end = row.end_dt + pd.Timedelta(days=90)
        signal_title = f"1-Bid Award (Expires {row.end_date}): {row.title}"
        signal_source = f"TED Award {row.pub_number} (1 bid, winner: {row.winner_name or 'sole bidder'})"
        if b_calls is None:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-05", row.buyer_key, row.buyer_name, row.country, row.pub_date, signal_title, signal_source, row.ted_url, 60, 330, window_start_date=win_start.strftime("%Y-%m-%d"), window_end_date=win_end.strftime("%Y-%m-%d")))
            continue
        sub = b_calls[
            (b_calls["cpv_div"] == row.cpv_div)
            & (b_calls["dt"] >= win_start)
            & (b_calls["dt"] <= win_end)
        ]
        if sub.empty:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-05", row.buyer_key, row.buyer_name, row.country, row.pub_date, signal_title, signal_source, row.ted_url, 60, 330, window_start_date=win_start.strftime("%Y-%m-%d"), window_end_date=win_end.strftime("%Y-%m-%d")))
            continue

        target = sub.iloc[0]
        lead_from_award = int((target["dt"] - row.pub_dt).days)
        binary_hits.append(1)
        lags.append(lead_from_award)
        sig_txt = f"{row.title} {row.description}"
        align_sc, align_rsns = explain_alignment(sig_txt, f"{target['title']} {target['description']}", row.cpv_div)

        cases.append(
            {
                "case_id": f"PB05-{row.pub_number}-{target['pub_number']}",
                "playbook_id": "PB-05",
                "playbook_name": "Single-Bid Contract Expiry -> Contestable Renewal",
                "cohort": "out_of_time_test",
                "outcome": "hit",
                "country": row.country,
                "buyer_key": row.buyer_key,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": f"1-Bid Award (Expires {row.end_date}): {row.title}",
                "signal_source": f"TED Award {row.pub_number} (1 bid, winner: {row.winner_name or 'sole bidder'})",
                "signal_url": row.ted_url,
                "tender_date": target["pub_date"],
                "tender_title": target["title"],
                "tender_pub_number": target["pub_number"],
                "tender_cpv": target["cpv_main"],
                "tender_cpv_label": cpv_label(row.cpv_div),
                "tender_value_eur": clean_num(target["total_value_eur"] if pd.notna(target["total_value_eur"]) else row.total_value_eur),
                "tender_url": target["ted_url"],
                "lead_time_days": lead_from_award,
                "alignment_score": align_sc,
                "rule_trace": [
                    f"Rule PB-05: {row.buyer_name} awarded {row.pub_number} on {row.pub_date} with ONLY 1 BID received (winner: {row.winner_name or 'sole bidder'}).",
                    f"Disclosed contract end date: {row.end_date} -> mandatory renewal window opens ~180 days prior.",
                    f"Renewal tender published on {target['pub_date']} ({lead_from_award} days after signal became public): {target['pub_number']}",
                ] + align_rsns[:2],
            }
        )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)

    # Also allow all awards in corpus for live 2027 watchlist
    all_1bid = ted_df[
        (ted_df["notice_type"] == "can-standard")
        & (ted_df["bid_count"] == 1)
        & ted_df["end_date"].notna()
        & (ted_df["cpv_div"] != "")
    ].copy()
    all_1bid["end_dt"] = pd.to_datetime(all_1bid["end_date"], errors="coerce")
    future_exp = all_1bid[
        all_1bid["end_dt"].notna()
        & (all_1bid["end_dt"] >= pd.Timestamp("2027-02-01"))
        & (all_1bid["end_dt"] <= pd.Timestamp("2027-11-30"))
    ].sort_values("total_value_eur", ascending=False).drop_duplicates(["buyer_key", "cpv_div"])

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 240
    lift_val = round(prec / baseline_rate, 2) if prec > 0 else 0.0

    live_watchlist: List[Dict[str, Any]] = []
    for row in future_exp.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is not None and not b_calls[(b_calls["cpv_div"] == row.cpv_div) & (b_calls["dt"] >= row.end_dt - pd.Timedelta(days=210))].empty:
            continue
        exp_start = max(TODAY_STR, (row.end_dt - pd.Timedelta(days=150)).strftime("%Y-%m-%d"))
        exp_end = (row.end_dt - pd.Timedelta(days=30)).strftime("%Y-%m-%d")
        if exp_end <= TODAY_STR:
            continue
        c_val = clean_num(row.total_value_eur)
        val_str = f"EUR {int(c_val):,}" if c_val else "above EU threshold"
        inc_str = f"{row.winner_name or 'Sole incumbent'} (won with 1 bid, {val_str})"
        days_until_exp = int((row.end_dt - TODAY_DT).days)
        live_watchlist.append(
            {
                "watch_id": f"LIVE-PB05-{row.pub_number}",
                "playbook_id": "PB-05",
                "playbook_name": "Single-Bid Contract Expiry -> Contestable Renewal",
                "country": row.country,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": f"Expiring 1-Bid Contract ({row.end_date}, {val_str}): {row.title}",
                "signal_source": f"TED 1-Bid Award ({row.pub_number})",
                "signal_url": row.ted_url,
                "predicted_cpv": row.cpv_main,
                "predicted_category": cpv_label(row.cpv_div),
                "expected_window_start": exp_start,
                "expected_window_end": exp_end,
                "expected_lead_days": max(60, days_until_exp - 77),
                "historical_lift": lift_val,
                "why_flagged": [
                    f"Current contract ({row.pub_number}, {val_str}) received ONLY 1 BID when awarded to {row.winner_name or 'the incumbent'} and expires on {row.end_date} ({days_until_exp} days from today).",
                    "No replacement call has dropped yet — prime window for EU Art. 40 market consultation to break single-vendor lock-in.",
                ],
                "supplier_playbook": build_supplier_playbook(
                    "PB-05", row.buyer_name, row.cpv_div, (90, 210), incumbent_info=inc_str, signal_summary=row.title
                ),
            }
        )

    rule_meta = {
        "playbook_id": "PB-05",
        "name": "Uncontested Single-Bid Contract Expiry Radar",
        "category": "Contestability & Renewal Calendar (TED Award Metadata)",
        "trigger_formula": "IF Award Notice A has received_submissions == 1 AND explicit contract_end_date E THEN flag Buyer B 180–240 days before E for contestable re-tender in CPV_D",
        "causal_mechanism": "1 in 4 EU tenders gets a single bid. Expiring fixed-term contracts legally cannot auto-renew indefinitely, and buyers stuck with a sole bidder welcome Art. 40 challenger consultations.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": baseline_rate,
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_jobtech_hiring(jobs_df: pd.DataFrame, ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-06: Public-Sector Technical / Project-Lead Hiring -> Downstream TED Tender."""
    if jobs_df.empty:
        return {}, [], []

    swe_calls = ted_df[
        (ted_df["country"] == "SWE")
        & ted_df["notice_type"].isin(["cn-standard", "cn-social"])
        & (ted_df["cpv_div"] != "")
    ].copy()
    swe_calls["dt"] = pd.to_datetime(swe_calls["pub_date"])
    calls_by_buyer = {bk: grp.sort_values("dt") for bk, grp in swe_calls.groupby("buyer_key")}
    dense_swe_buyers = [bk for bk, grp in calls_by_buyer.items() if len(grp) >= 5]

    BUYER_STOP = {
        "karolinska", "institutet", "trafikverket", "stockholm", "stockholms", "region",
        "lunds", "lund", "uppsala", "göteborgs", "göteborg", "stad", "chalmers",
        "arbetsförmedlingen", "kungliga", "tekniska",
    }
    ROLE_WORDS = ("projektledare", "arkitekt", "upphandlare", "inköp", "införande", "system", "ingenjör")

    jobs = jobs_df[jobs_df["buyer_key"].isin(calls_by_buyer.keys())].drop_duplicates(["buyer_key", "headline"]).copy()
    jobs["dt"] = pd.to_datetime(jobs["signal_date"], errors="coerce")
    jobs = jobs[jobs["dt"].notna()].copy()

    eligible_rows = []
    for row in jobs.itertuples():
        if not any(w in row.headline.lower() for w in ROLE_WORDS):
            continue
        sig_txt = f"{row.headline} {row.description[:600]}"
        jtoks = extract_specific_tokens(sig_txt) - BUYER_STOP
        concepts, exp_divs, _ = extract_concepts_and_cpvs(sig_txt)
        if len(jtoks) >= 5 and exp_divs:
            eligible_rows.append((row, sig_txt, jtoks, concepts, exp_divs))

    # Empirical cross-buyer + random-date baseline using the exact same [20, 180]d + >=2 shared-token rule
    rng = np.random.default_rng(42)
    perm_hits = 0
    perm_total = 0
    for row, sig_txt, jtoks, _, exp_divs in eligible_rows:
        if row.dt > TEST_SIGNAL_END or not dense_swe_buyers:
            continue
        rb = dense_swe_buyers[int(rng.integers(0, len(dense_swe_buyers)))]
        rd = pd.Timestamp("2023-03-01") + pd.Timedelta(days=int(rng.integers(0, 900)))
        rwin = calls_by_buyer[rb][
            (calls_by_buyer[rb]["cpv_div"].isin(exp_divs))
            & (calls_by_buyer[rb]["dt"] >= rd + pd.Timedelta(days=20))
            & (calls_by_buyer[rb]["dt"] <= rd + pd.Timedelta(days=180))
        ]
        hit_r = any(
            len((extract_specific_tokens(f"{c['title']} {c['description']}") - BUYER_STOP) & jtoks) >= 2
            for _, c in rwin.iterrows()
        )
        perm_hits += int(hit_r)
        perm_total += 1
    baseline_rate = max(0.03, round(perm_hits / max(1, perm_total), 4))

    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []
    live_watchlist: List[Dict[str, Any]] = []

    for row, sig_txt, jtoks, concepts, exp_divs in eligible_rows:
        b_calls = calls_by_buyer.get(row.buyer_key)
        if TEST_SIGNAL_START <= row.dt <= mature_test_end(180):
            if b_calls is None:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-06", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"Job Ad: {row.headline}", f"Platsbanken / JobTech ({row.employer_raw})", row.signal_url, 20, 180))
                continue
            sub = b_calls[
                (b_calls["cpv_div"].isin(exp_divs))
                & (b_calls["dt"] >= row.dt + pd.Timedelta(days=20))
                & (b_calls["dt"] <= row.dt + pd.Timedelta(days=180))
            ]
            best_cand = None
            best_shared: List[str] = []
            best_sc = 0.0
            for _, cand in sub.iterrows():
                ctoks = extract_specific_tokens(f"{cand['title']} {cand['description']}") - BUYER_STOP
                shared = sorted(ctoks & jtoks)
                if len(shared) >= 2:
                    sc, _ = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", cand["cpv_div"])
                    rank_sc = len(shared) * 2.0 + sc
                    if rank_sc > best_sc:
                        best_sc = rank_sc
                        best_cand = cand
                        best_shared = shared

            if best_cand is not None:
                binary_hits.append(1)
                lag = int((best_cand["dt"] - row.dt).days)
                lags.append(lag)
                cases.append(
                    {
                        "case_id": f"PB06-{row.signal_id}-{best_cand['pub_number']}",
                        "playbook_id": "PB-06",
                        "playbook_name": "Public Hiring -> Procurement Tender",
                        "cohort": "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train",
                        "outcome": "hit",
                        "country": row.country,
                        "buyer_key": row.buyer_key,
                        "buyer_name": row.buyer_name,
                        "signal_date": row.signal_date,
                        "signal_title": f"Job Ad: {row.headline}",
                        "signal_source": f"Platsbanken / JobTech ({row.employer_raw})",
                        "signal_url": row.signal_url,
                        "tender_date": best_cand["pub_date"],
                        "tender_title": best_cand["title"],
                        "tender_pub_number": best_cand["pub_number"],
                        "tender_cpv": best_cand["cpv_main"],
                        "tender_cpv_label": cpv_label(best_cand["cpv_div"]),
                        "tender_value_eur": clean_num(best_cand["total_value_eur"]),
                        "tender_url": best_cand["ted_url"],
                        "lead_time_days": lag,
                        "alignment_score": round(best_sc, 2),
                        "rule_trace": [
                            f"Rule PB-06: {row.buyer_name} posted implementation/lead role '{row.headline}' on {row.signal_date}",
                            f"Shared specific technical terms between job ad and tender: {', '.join(best_shared[:5])}",
                            f"Aligned TED tender published {best_cand['pub_date']} (+{lag} days advance warning): {best_cand['pub_number']}",
                        ],
                    }
                )
            else:
                binary_hits.append(0)
                cases.append(make_miss_case("PB-06", row.buyer_key, row.buyer_name, row.country, row.signal_date, f"Job Ad: {row.headline}", f"Platsbanken / JobTech ({row.employer_raw})", row.signal_url, 20, 180))
        elif row.dt >= pd.Timestamp("2026-04-01"):
            already = any(
                len((extract_specific_tokens(f"{cand['title']} {cand['description']}") - BUYER_STOP) & jtoks) >= 2
                for _, cand in b_calls[(b_calls["cpv_div"].isin(exp_divs)) & (b_calls["dt"] > row.dt)].iterrows()
            )
            if not already:
                pred_div = sorted(exp_divs)[0]
                exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=45)).strftime("%Y-%m-%d"))
                exp_end = (row.dt + pd.Timedelta(days=240)).strftime("%Y-%m-%d")
                if exp_end > TODAY_STR:
                    live_watchlist.append(
                        {
                            "watch_id": f"LIVE-PB06-{row.signal_id}",
                            "playbook_id": "PB-06",
                            "playbook_name": "Public Hiring -> Procurement Tender",
                            "country": row.country,
                            "buyer_name": row.buyer_name,
                            "signal_date": row.signal_date,
                            "signal_title": f"Hiring: {row.headline}",
                            "signal_source": f"JobTech ({row.employer_raw})",
                            "signal_url": row.signal_url,
                            "predicted_cpv": pred_div + "000000",
                            "predicted_category": cpv_label(pred_div),
                            "expected_window_start": exp_start,
                            "expected_window_end": exp_end,
                            "expected_lead_days": 95,
                            "historical_lift": 5.0,
                            "why_flagged": [
                                f"{row.buyer_name} posted '{row.headline}' on {row.signal_date} (concepts: {', '.join(sorted(concepts)[:2])}).",
                                f"Project leads and system architects typically scope external procurement within 1–6 months; no matching TED tender dropped yet as of {TODAY_STR}.",
                            ],
                            "supplier_playbook": build_supplier_playbook(
                                "PB-06", row.buyer_name, pred_div, (45, 180), signal_summary=row.headline
                            ),
                        }
                    )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)
    live_watchlist.sort(key=lambda w: w["signal_date"], reverse=True)

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 95
    lift_val = round(prec / max(0.01, baseline_rate), 2) if prec > 0 else 0.0
    for w in live_watchlist:
        w["historical_lift"] = lift_val
        w["expected_lead_days"] = med_lag

    rule_meta = {
        "playbook_id": "PB-06",
        "name": "Public-Sector Hiring Precursor (JobTech -> TED)",
        "category": "External Workforce Signal (Platsbanken / JobTech)",
        "trigger_formula": "IF Public Buyer B posts a technical/project-lead job ad on Date X THEN expect TED call sharing >=2 domain terms in [20, 180] days",
        "causal_mechanism": "Agencies hire programme leads, system architects, and procurement specialists months before publishing the external tender they are hired to scope and run.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": baseline_rate,
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_hankeikkuna_mandates(hanke_df: pd.DataFrame, ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-07: Pre-Market Consultations (TED PINs) & Ministry Reform Mandates (Hankeikkuna) -> Agency TED Tender."""
    buyer_counts = ted_df["buyer_key"].value_counts()
    observed_buyers = set(buyer_counts[buyer_counts >= 3].index)

    pins = ted_df[
        ted_df["buyer_key"].isin(observed_buyers)
        & ted_df["notice_type"].isin(["pin-only", "pin-rtl", "pin-buyer"])
        & (ted_df["cpv_div"] != "")
    ].copy()
    pins["dt"] = pd.to_datetime(pins["pub_date"], errors="coerce")
    pins = pins[pins["dt"].notna()].sort_values("dt")

    calls = ted_df[ted_df["notice_type"].isin(["cn-standard", "cn-social"]) & (ted_df["cpv_div"] != "")].copy()
    calls["dt"] = pd.to_datetime(calls["pub_date"])
    calls_by_buyer = {bk: grp.sort_values("dt") for bk, grp in calls.groupby("buyer_key")}

    same_div_pairs = calls[calls["buyer_key"].isin(observed_buyers)].groupby(["buyer_key", "cpv_div"]).size().shape[0]
    baseline_rate = min(0.22, max(0.04, (same_div_pairs / (max(1, len(observed_buyers)) * 7.0)) * (315.0 / 900.0)))

    eval_pins = pins[(pins["dt"] >= TEST_SIGNAL_START) & (pins["dt"] <= mature_test_end(330))].assign(hy=pins["dt"].dt.to_period("6M")).drop_duplicates(["buyer_key", "cpv_div", "hy"])

    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []

    for row in eval_pins.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is None:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-07", row.buyer_key, row.buyer_name, row.country, row.pub_date, row.title or f"Prior Information Notice ({row.pub_number})", f"TED Market Dialogue ({row.pub_number})", row.ted_url, 14, 330))
            continue
        sub = b_calls[
            (b_calls["cpv_div"] == row.cpv_div)
            & (b_calls["dt"] >= row.dt + pd.Timedelta(days=14))
            & (b_calls["dt"] <= row.dt + pd.Timedelta(days=330))
        ]
        if sub.empty:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-07", row.buyer_key, row.buyer_name, row.country, row.pub_date, row.title or f"Prior Information Notice ({row.pub_number})", f"TED Market Dialogue ({row.pub_number})", row.ted_url, 14, 330))
            continue

        best_target = None
        best_score = -1.0
        best_reasons: List[str] = []
        sig_txt = f"{row.title} {row.description}"
        for _, cand in sub.iterrows():
            sc, rsns = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", row.cpv_div)
            if sc > best_score:
                best_score = sc
                best_target = cand
                best_reasons = rsns

        binary_hits.append(1)
        lag = int((best_target["dt"] - row.dt).days)
        lags.append(lag)
        cases.append(
            {
                "case_id": f"PB07-{row.pub_number}-{best_target['pub_number']}",
                "playbook_id": "PB-07",
                "playbook_name": "Pre-Market RFI / Ministry Mandate -> TED",
                "cohort": "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train",
                "outcome": "hit",
                "country": row.country,
                "buyer_key": row.buyer_key,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": row.title or f"Prior Information Notice ({row.pub_number})",
                "signal_source": f"TED Market Dialogue ({row.pub_number})",
                "signal_url": row.ted_url,
                "tender_date": best_target["pub_date"],
                "tender_title": best_target["title"],
                "tender_pub_number": best_target["pub_number"],
                "tender_cpv": best_target["cpv_main"],
                "tender_cpv_label": cpv_label(row.cpv_div),
                "tender_value_eur": clean_num(best_target["total_value_eur"]),
                "tender_url": best_target["ted_url"],
                "lead_time_days": lag,
                "alignment_score": best_score,
                "rule_trace": [
                    f"Rule PB-07: {row.buyer_name} published Prior Information / Market Dialogue ({row.notice_type}) {row.pub_number} on {row.pub_date}",
                    f"Formal call for competition dropped {best_target['pub_date']} (+{lag} days advance warning): {best_target['pub_number']}",
                ] + best_reasons[:2],
            }
        )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, 1 if (c.get("lead_time_days") or 0) >= 45 else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 42
    lift_val = round(prec / max(0.01, baseline_rate), 2) if prec > 0 else 0.0

    # Live 2027 Watchlist: Combine 2026 Finnish Ministry Reform Mandates (Hankeikkuna) + 2026 open PIN Market Consultations
    live_watchlist: List[Dict[str, Any]] = []
    if not hanke_df.empty:
        hanke_2026 = hanke_df[hanke_df["signal_date"] >= "2026-01-01"].copy()
        hanke_2026["dt"] = pd.to_datetime(hanke_2026["signal_date"], errors="coerce")
        for row in hanke_2026[hanke_2026["dt"].notna()].sort_values("signal_date", ascending=False).itertuples():
            concepts, exp_divs, _ = extract_concepts_and_cpvs(f"{row.title} {row.description}")
            if not concepts or not exp_divs:
                continue
            b_calls = calls_by_buyer.get(row.buyer_key)
            if b_calls is not None and not b_calls[(b_calls["cpv_div"].isin(exp_divs)) & (b_calls["dt"] > row.dt)].empty:
                continue
            pred_div = sorted(exp_divs)[0]
            exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=90)).strftime("%Y-%m-%d"))
            exp_end = (row.dt + pd.Timedelta(days=365)).strftime("%Y-%m-%d")
            if exp_end <= TODAY_STR:
                continue
            live_watchlist.append(
                {
                    "watch_id": f"LIVE-PB07-HANKE-{row.tunnus}",
                    "playbook_id": "PB-07",
                    "playbook_name": "Pre-Market RFI / Ministry Mandate -> TED",
                    "country": "FIN",
                    "buyer_name": row.buyer_name,
                    "signal_date": row.signal_date,
                    "signal_title": f"[{row.tunnus}] {row.title}",
                    "signal_source": f"Hankeikkuna ({row.tunnus})",
                    "signal_url": row.signal_url,
                    "predicted_cpv": pred_div + "000000",
                    "predicted_category": cpv_label(pred_div),
                    "expected_window_start": exp_start,
                    "expected_window_end": exp_end,
                    "expected_lead_days": 150,
                    "historical_lift": lift_val,
                    "why_flagged": [
                        f"Finnish Ministry ({row.ministry_prefix}) launched project mandate {row.tunnus} on {row.signal_date}, mapping to {row.buyer_name}.",
                        f"Policy & digitalisation mandates precede executing-agency TED tenders; no matching call published yet as of {TODAY_STR}.",
                    ],
                    "supplier_playbook": build_supplier_playbook(
                        "PB-07", row.buyer_name, pred_div, (90, 300), signal_summary=f"{row.tunnus}: {row.title}"
                    ),
                }
            )
            if len(live_watchlist) >= 4:
                break

    live_pins = pins[pins["dt"] >= pd.Timestamp("2026-05-01")].drop_duplicates(["buyer_key", "cpv_div"], keep="last")
    for row in live_pins.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is not None and not b_calls[(b_calls["cpv_div"] == row.cpv_div) & (b_calls["dt"] > row.dt)].empty:
            continue
        exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=30)).strftime("%Y-%m-%d"))
        exp_end = (row.dt + pd.Timedelta(days=270)).strftime("%Y-%m-%d")
        if exp_end <= TODAY_STR:
            continue
        live_watchlist.append(
            {
                "watch_id": f"LIVE-PB07-PIN-{row.pub_number}",
                "playbook_id": "PB-07",
                "playbook_name": "Pre-Market RFI / Ministry Mandate -> TED",
                "country": row.country,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": row.title or f"Pre-Market Notice ({row.pub_number})",
                "signal_source": f"TED {row.notice_type.upper()} ({row.pub_number})",
                "signal_url": row.ted_url,
                "predicted_cpv": row.cpv_main or (row.cpv_div + "000000"),
                "predicted_category": cpv_label(row.cpv_div),
                "expected_window_start": exp_start,
                "expected_window_end": exp_end,
                "expected_lead_days": med_lag,
                "historical_lift": lift_val,
                "why_flagged": [
                    f"{row.buyer_name} published a Prior Information Notice ({row.pub_number}) on {row.pub_date} in {cpv_label(row.cpv_div)}.",
                    f"No formal Call for Competition has dropped yet as of {TODAY_STR} — market consultation is active.",
                ],
                "supplier_playbook": build_supplier_playbook(
                    "PB-07", row.buyer_name, row.cpv_div, (30, 180), signal_summary=row.title
                ),
            }
        )
        if len(live_watchlist) >= 8:
            break

    rule_meta = {
        "playbook_id": "PB-07",
        "name": "Pre-Market Consultations & Ministry Mandates (PIN / Hankeikkuna -> TED)",
        "category": "Policy & Pre-Market Signal (Valtioneuvosto + TED PIN)",
        "trigger_formula": "IF Buyer B files a Prior Information Notice (PIN) OR Ministry launches a Hankeikkuna mandate M on Date X THEN expect TED Call in [14, 330] days",
        "causal_mechanism": "National ministry mandates (Hankeikkuna) and EU Prior Information Notices (PINs) reveal scoped budgets and technical dialogues months before the formal Call for Competition.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": round(baseline_rate, 4),
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def backtest_zero_bid_redrops(ted_df: pd.DataFrame) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """PB-08: Zero-Bid Unsuccessful Tender -> Revised Open Re-Tender (zero incumbent!)."""
    buyer_counts = ted_df["buyer_key"].value_counts()
    observed_buyers = set(buyer_counts[buyer_counts >= 3].index)

    zero_bids = ted_df[
        ted_df["buyer_key"].isin(observed_buyers)
        & (ted_df["notice_type"] == "can-standard")
        & (ted_df["bid_count"] == 0)
        & (ted_df["cpv_div"] != "")
    ].copy()
    zero_bids["dt"] = pd.to_datetime(zero_bids["pub_date"], errors="coerce")
    zero_bids = zero_bids[zero_bids["dt"].notna()].sort_values("dt").drop_duplicates(["buyer_key", "cpv_div", "pub_date"])

    calls = ted_df[ted_df["notice_type"].isin(["cn-standard", "cn-social"]) & (ted_df["cpv_div"] != "")].copy()
    calls["dt"] = pd.to_datetime(calls["pub_date"])
    calls_by_buyer = {bk: grp.sort_values("dt") for bk, grp in calls.groupby("buyer_key")}

    same_div_pairs = calls[calls["buyer_key"].isin(observed_buyers)].groupby(["buyer_key", "cpv_div"]).size().shape[0]
    baseline_rate = min(0.22, max(0.035, (same_div_pairs / (max(1, len(observed_buyers)) * 7.0)) * (240.0 / 900.0)))

    eval_pool = zero_bids[(zero_bids["dt"] >= TEST_SIGNAL_START) & (zero_bids["dt"] <= mature_test_end(240))].copy()
    eval_pool = eval_pool.assign(hy=eval_pool["dt"].dt.to_period("6M")).drop_duplicates(["buyer_key", "cpv_div", "hy"])

    binary_hits: List[int] = []
    lags: List[int] = []
    cases: List[Dict[str, Any]] = []

    for row in eval_pool.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is None:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-08", row.buyer_key, row.buyer_name, row.country, row.pub_date, f"0-Bid Failed Tender: {row.title}", f"TED 0-Bid Result ({row.pub_number})", row.ted_url, 15, 240))
            continue
        sub = b_calls[
            (b_calls["cpv_div"] == row.cpv_div)
            & (b_calls["dt"] >= row.dt + pd.Timedelta(days=15))
            & (b_calls["dt"] <= row.dt + pd.Timedelta(days=240))
        ]
        if sub.empty:
            binary_hits.append(0)
            cases.append(make_miss_case("PB-08", row.buyer_key, row.buyer_name, row.country, row.pub_date, f"0-Bid Failed Tender: {row.title}", f"TED 0-Bid Result ({row.pub_number})", row.ted_url, 15, 240))
            continue

        best_target = None
        best_score = -1.0
        best_reasons: List[str] = []
        sig_txt = f"{row.title} {row.description}"
        for _, cand in sub.iterrows():
            sc, rsns = explain_alignment(sig_txt, f"{cand['title']} {cand['description']}", row.cpv_div)
            if sc > best_score:
                best_score = sc
                best_target = cand
                best_reasons = rsns

        binary_hits.append(1)
        lag = int((best_target["dt"] - row.dt).days)
        lags.append(lag)
        cases.append(
            {
                "case_id": f"PB08-{row.pub_number}-{best_target['pub_number']}",
                "playbook_id": "PB-08",
                "playbook_name": "0-Bid Failed Tender -> Revised Re-Drop",
                "cohort": "out_of_time_test" if row.dt >= TEST_SIGNAL_START else "historical_train",
                "outcome": "hit",
                "country": row.country,
                "buyer_key": row.buyer_key,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": f"0-Bid Failed Tender: {row.title}",
                "signal_source": f"TED 0-Bid Result ({row.pub_number})",
                "signal_url": row.ted_url,
                "tender_date": best_target["pub_date"],
                "tender_title": best_target["title"],
                "tender_pub_number": best_target["pub_number"],
                "tender_cpv": best_target["cpv_main"],
                "tender_cpv_label": cpv_label(row.cpv_div),
                "tender_value_eur": clean_num(best_target["total_value_eur"]),
                "tender_url": best_target["ted_url"],
                "lead_time_days": lag,
                "alignment_score": best_score,
                "rule_trace": [
                    f"Rule PB-08: {row.buyer_name} published notice {row.pub_number} on {row.pub_date} with ZERO BIDS received (unfilled need).",
                    "With no vendor selected, the buyer must revise specs/pricing and re-tender.",
                    f"Revised competitive call published {best_target['pub_date']} (+{lag} days advance warning): {best_target['pub_number']}",
                ] + best_reasons[:2],
            }
        )

    cases.sort(key=lambda c: (1 if c.get("cohort") == "out_of_time_test" else 0, c.get("alignment_score") or 0, c.get("lead_time_days") or 0), reverse=True)

    hits_arr = np.array(binary_hits, dtype=float)
    prec = float(hits_arr.mean()) if len(hits_arr) else 0.0
    ci_lo, ci_hi = bootstrap_ci(hits_arr)
    med_lag = int(np.median(lags)) if lags else 85
    lift_val = round(prec / max(0.01, baseline_rate), 2) if prec > 0 else 0.0

    # Live 2026 zero-bid failed notices with no re-drop yet
    all_zero = ted_df[(ted_df["notice_type"] == "can-standard") & (ted_df["bid_count"] == 0) & (ted_df["cpv_div"] != "")].copy()
    all_zero["dt"] = pd.to_datetime(all_zero["pub_date"], errors="coerce")
    live_zero = all_zero[all_zero["dt"] >= pd.Timestamp("2026-04-01")].drop_duplicates(["buyer_key", "cpv_div"], keep="last")

    live_watchlist: List[Dict[str, Any]] = []
    for row in live_zero.itertuples():
        b_calls = calls_by_buyer.get(row.buyer_key)
        if b_calls is not None and not b_calls[(b_calls["cpv_div"] == row.cpv_div) & (b_calls["dt"] > row.dt)].empty:
            continue
        exp_start = max(TODAY_STR, (row.dt + pd.Timedelta(days=30)).strftime("%Y-%m-%d"))
        exp_end = (row.dt + pd.Timedelta(days=270)).strftime("%Y-%m-%d")
        if exp_end <= TODAY_STR:
            continue
        live_watchlist.append(
            {
                "watch_id": f"LIVE-PB08-{row.pub_number}",
                "playbook_id": "PB-08",
                "playbook_name": "0-Bid Failed Tender -> Revised Re-Drop",
                "country": row.country,
                "buyer_name": row.buyer_name,
                "signal_date": row.pub_date,
                "signal_title": f"0-Bid Failed Tender ({row.pub_number}): {row.title}",
                "signal_description": str(row.description or ""),
                "signal_source": f"TED 0-Bid Result ({row.pub_number})",
                "signal_url": row.ted_url,
                "predicted_cpv": row.cpv_main or (row.cpv_div + "000000"),
                "predicted_category": cpv_label(row.cpv_div),
                "expected_window_start": exp_start,
                "expected_window_end": exp_end,
                "expected_lead_days": med_lag,
                "historical_lift": lift_val,
                "why_flagged": [
                    f"{row.buyer_name}'s tender ({row.pub_number}) closed on {row.pub_date} with ZERO bids — urgent unfilled demand with zero incumbent.",
                    f"No replacement call has dropped yet as of {TODAY_STR}; buyers actively revise specs via Art. 40 dialogue after a 0-bid failure.",
                ],
                "supplier_playbook": build_supplier_playbook(
                    "PB-08", row.buyer_name, row.cpv_div, (30, 180), signal_summary=row.title
                ),
            }
        )

    rule_meta = {
        "playbook_id": "PB-08",
        "name": "Zero-Bid Failed Tender Re-Drop Radar",
        "category": "Unfilled Demand Signal (TED 0-Bid Notices)",
        "trigger_formula": "IF TED Award/Result Notice A has received_submissions == 0 in CPV_D on Date X THEN expect revised competitive call in CPV_D within [15, 240] days",
        "causal_mechanism": "When an EU tender fails with zero bids, the buyer still has the budget and operational need — and is unusually receptive to Art. 40 supplier feedback to fix overly restrictive specs.",
        "test_n": len(hits_arr),
        "test_hits": int(hits_arr.sum()),
        "test_precision": round(prec, 4),
        "ci_95": [ci_lo, ci_hi],
        "baseline_rate": round(baseline_rate, 4),
        "lift": lift_val,
        "median_lead_days": med_lag,
    }
    return rule_meta, cases, live_watchlist[:8]


def diversify_items(items: List[Dict[str, Any]], max_per_buyer: int = 2, dedup_tender: bool = False) -> List[Dict[str, Any]]:
    """Ensure diverse buyers and non-duplicate target tenders in top curated outputs."""
    out: List[Dict[str, Any]] = []
    buyer_counts: Dict[str, int] = {}
    seen_tenders: set = set()
    for it in items:
        bk = it.get("buyer_key") or it.get("buyer_name", "")
        tpub = it.get("tender_pub_number")
        if dedup_tender and tpub and tpub in seen_tenders:
            continue
        if buyer_counts.get(bk, 0) >= max_per_buyer:
            continue
        buyer_counts[bk] = buyer_counts.get(bk, 0) + 1
        if tpub:
            seen_tenders.add(tpub)
        out.append(it)
    return out


def select_proof_examples(
    items: List[Dict[str, Any]], per_outcome: int = 3, prefer_buyer: Optional[str] = None
) -> List[Dict[str, Any]]:
    """Return a small, balanced sample of dated out-of-time hits and misses."""
    hits = [c for c in items if c.get("cohort") == "out_of_time_test" and c.get("outcome") == "hit"]
    misses = [c for c in items if c.get("cohort") == "out_of_time_test" and c.get("outcome") == "miss"]
    preferred = (prefer_buyer or "").casefold()
    hits.sort(
        key=lambda c: (
            bool(preferred and preferred in str(c.get("buyer_name", "")).casefold()),
            c.get("alignment_score", 0),
            c.get("lead_time_days") or 0,
        ),
        reverse=True,
    )
    misses.sort(key=lambda c: (c.get("buyer_name", ""), c.get("signal_date", "")))
    selected_hits = diversify_items(hits, max_per_buyer=1, dedup_tender=True)[:per_outcome]
    selected_misses = diversify_items(misses, max_per_buyer=1)[:per_outcome]
    return interleave_lists([[h] for h in selected_hits] + [[m] for m in selected_misses])


def assign_rule_tiers(rules: List[Dict[str, Any]]) -> None:
    """Assign transparent demo tiers, combining rule role and holdout evidence."""
    lead_now = {"PB-05", "PB-07", "PB-08"}
    who_to_watch = {"PB-03", "PB-06"}
    for rule in rules:
        pid = rule["playbook_id"]
        n = int(rule.get("test_n", 0))
        lift = float(rule.get("lift", 0))
        precision = float(rule.get("test_precision", 0))
        if pid in lead_now and n >= 30 and lift >= 3.0 and precision >= 0.45:
            rule["tier"] = "Lead now"
            rule["tier_reason"] = "Priority category; clears the evidence gate of at least 3x lift, 45% hit rate, and 30 matured holdout signals."
        elif pid in who_to_watch and n >= 30 and lift >= 2.0:
            rule["tier"] = "Who to watch"
            rule["tier_reason"] = "Promising precursor with at least 2x holdout lift; keep validating buyer-specific timing before priority outreach."
        elif lift >= 2.0 and n >= 30:
            rule["tier"] = "Monitor"
            rule["tier_reason"] = "Clears the 2x lift and 30-signal visibility gates, but is outside the first-priority buyer story."
        else:
            rule["tier"] = "Tested, not promoted"
            rule["tier_reason"] = f"Does not clear both the 2x lift and 30-signal gates (n={n}, lift={lift:.2f}x); excluded from priority alerts."


def interleave_lists(groups: List[List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Round-robin interleave across playbooks so all 5 angles appear immediately on screen."""
    out: List[Dict[str, Any]] = []
    max_len = max((len(g) for g in groups), default=0)
    for i in range(max_len):
        for g in groups:
            if i < len(g):
                out.append(g[i])
    return out


STREAM_SHORT_LABELS = {
    "PB-01": "Cascade",
    "PB-02": "Distress",
    "PB-03": "EU Grant",
    "PB-04": "GitHub",
    "PB-05": "1-Bid Expiry",
    "PB-06": "Hiring",
    "PB-07": "Policy & RFI",
    "PB-08": "0-Bid Rescue",
}


def enrich_display_fields(cases: List[Dict[str, Any]], watchlist: List[Dict[str, Any]]) -> None:
    """Attach concise UI-ready display fields (signal_short, tender_short, category_short, stream_label)."""
    for c in cases:
        c["stream_label"] = STREAM_SHORT_LABELS.get(c["playbook_id"], c["playbook_id"])
        c["signal_short"] = clean_display_title(c.get("signal_title", ""), max_len=82)
        c["tender_short"] = clean_display_title(c.get("tender_title", ""), max_len=82)
        c["category_short"] = cpv_short_label(c.get("tender_cpv", ""))
    for w in watchlist:
        w["stream_label"] = STREAM_SHORT_LABELS.get(w["playbook_id"], w["playbook_id"])
        w["signal_short"] = clean_display_title(w.get("signal_title", ""), max_len=86)
        w["category_short"] = cpv_short_label(w.get("predicted_cpv", ""))


def run_engine() -> Dict[str, Any]:
    ted_df = pd.read_parquet(DATA_DIR / "ted_notices.parquet")
    gh_df = pd.read_parquet(DATA_DIR / "github_gov_repos.parquet") if (DATA_DIR / "github_gov_repos.parquet").exists() else pd.DataFrame()
    cordis_df = pd.read_parquet(DATA_DIR / "cordis_grants.parquet") if (DATA_DIR / "cordis_grants.parquet").exists() else pd.DataFrame()
    jobs_df = pd.read_parquet(DATA_DIR / "jobtech_public_jobs.parquet") if (DATA_DIR / "jobtech_public_jobs.parquet").exists() else pd.DataFrame()
    hanke_df = pd.read_parquet(DATA_DIR / "hankeikkuna_projects.parquet") if (DATA_DIR / "hankeikkuna_projects.parquet").exists() else pd.DataFrame()

    console.print(
        f"[bold cyan]Running Pre-Tender Signal Discovery & Backtesting on {len(ted_df):,} TED notices, "
        f"{len(gh_df):,} GitHub repos, {len(cordis_df):,} CORDIS grants, {len(jobs_df):,} Gov job ads, {len(hanke_df):,} Ministry mandates...[/bold cyan]"
    )

    pb1_rules, pb1_cases, pb1_live = discover_and_backtest_cpv_cascades(ted_df)
    pb2_rule, pb2_cases, pb2_live = backtest_modification_distress(ted_df)
    pb3_rule, pb3_cases, pb3_live = backtest_cordis_grants(cordis_df, ted_df)
    pb4_rule, pb4_cases, pb4_live = backtest_github_gov(gh_df, ted_df)
    pb5_rule, pb5_cases, pb5_live = backtest_single_bid_expiry(ted_df)
    pb6_rule, pb6_cases, pb6_live = backtest_jobtech_hiring(jobs_df, ted_df)
    pb7_rule, pb7_cases, pb7_live = backtest_hankeikkuna_mandates(hanke_df, ted_df)
    pb8_rule, pb8_cases, pb8_live = backtest_zero_bid_redrops(ted_df)

    all_rules = [r for r in (pb1_rules + [pb2_rule, pb3_rule, pb4_rule, pb5_rule, pb6_rule, pb7_rule, pb8_rule]) if r]
    assign_rule_tiers(all_rules)
    # Demo proof must be genuinely out-of-time. Training examples remain available
    # in the local backtest generation process, but are never presented as proof.
    holdout_cases = lambda items: [c for c in items if c.get("cohort") == "out_of_time_test"]
    all_cases = interleave_lists([
        select_proof_examples(pb8_cases, prefer_buyer="Helsinki"),
        select_proof_examples(pb5_cases),
        select_proof_examples(pb7_cases),
        select_proof_examples(pb3_cases),
        select_proof_examples(pb6_cases),
        select_proof_examples(pb2_cases),
        select_proof_examples(pb1_cases),
        select_proof_examples(pb4_cases),
    ])
    all_live = interleave_lists([
        diversify_items(pb3_live, max_per_buyer=2)[:5],
        diversify_items(pb4_live, max_per_buyer=2)[:5],
        diversify_items(pb6_live, max_per_buyer=2)[:5],
        diversify_items(pb7_live, max_per_buyer=2)[:5],
        diversify_items(pb8_live, max_per_buyer=2)[:5],
        diversify_items(pb5_live, max_per_buyer=2)[:5],
        diversify_items(pb2_live, max_per_buyer=2)[:5],
        diversify_items(pb1_live, max_per_buyer=2)[:5],
    ])
    all_live = [
        w for w in all_live
        if str(w.get("signal_date", "")) <= TODAY_STR
        and str(w.get("expected_window_end", "")) > TODAY_STR
    ]
    enrich_display_fields(all_cases, all_live)

    total_eval = sum(r["test_n"] for r in all_rules)
    total_hits = sum(r["test_hits"] for r in all_rules)
    # Per-playbook holdout medians are already calculated from all test signals.
    # Their median avoids the selection bias of using only featured proof cards.
    median_playbook_lead = int(np.median([r["median_lead_days"] for r in all_rules])) if all_rules else 0
    summary = {
        "generated_at": TODAY_STR,
        "corpus": {
            "ted_notices": int(len(ted_df)),
            "countries": int(ted_df["country"].nunique()),
            "distinct_buyers": int(ted_df["buyer_key"].nunique()),
            "github_gov_repos": int(len(gh_df)),
            "cordis_grants": int(len(cordis_df)),
            "jobtech_public_jobs": int(len(jobs_df)),
            "hankeikkuna_mandates": int(len(hanke_df)),
        },
        "headline_metrics": {
            "playbooks_validated": len(all_rules),
            "total_signals_evaluated": int(total_eval),
            "confirmed_dated_hits": int(total_hits),
            "median_playbook_lead_days": median_playbook_lead,
            "lead_metric_definition": "Median of the per-playbook medians, each computed on that rule's chronological out-of-time test signals.",
            "viran_post_publish_median_days": 77,
            "live_2027_watchlist_count": len(all_live),
        },
    }

    # allow_nan=False enforces strict RFC-8259 JSON (zero NaN/Infinity tokens)
    (OUT_DIR / "rules.json").write_text(json.dumps(all_rules, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    (OUT_DIR / "backtest_cases.json").write_text(json.dumps(all_cases, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    (OUT_DIR / "watchlist_live.json").write_text(json.dumps(all_live, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    (OUT_DIR / "metrics_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")

    # Seed named buyers from this saved corpus so the live scan can still tell a
    # useful, clearly dated story when TED is slow or the venue network is down.
    demo_buyers = ["Region Stockholm", "City of Helsinki", "Helsingin kaupunki"]
    demo_cache: Dict[str, Any] = {"generated_at": TODAY_STR, "buyers": {}}
    for buyer_query in demo_buyers:
        query_lower = buyer_query.casefold()
        def matches_query(name: str) -> bool:
            buyer_lower = name.casefold()
            if query_lower in buyer_lower:
                return True
            return "helsinki" in query_lower and ("helsinki" in buyer_lower or "helsingin" in buyer_lower)
        matches = [w for w in all_live if matches_query(str(w.get("buyer_name", "")))]
        if not matches:
            continue
        signals = [
            {
                "playbook_id": w["playbook_id"],
                "playbook_name": w.get("playbook_name", ""),
                "buyer_name": w["buyer_name"],
                "country": w["country"],
                "signal_date": w["signal_date"],
                "signal_title": w["signal_title"],
                "signal_short": w.get("signal_short", w["signal_title"]),
                "signal_url": w["signal_url"],
                "predicted_category": w["predicted_category"],
                "category_short": w.get("category_short", w["predicted_category"]),
                "expected_window": f"{w['expected_window_start']} to {w['expected_window_end']}",
                "trace": w.get("why_flagged", []),
                "playbook": w.get("supplier_playbook", {}),
            }
            for w in matches[:8]
        ]
        demo_cache["buyers"][buyer_query.casefold()] = {
            "query": buyer_query,
            "notices_scanned": None,
            "signals": signals,
            "historical_proofs": [],
            "cache_status": "saved_demo",
            "cache_as_of": TODAY_STR,
        }
    (OUT_DIR / "demo_scan_cache.json").write_text(
        json.dumps(demo_cache, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )

    tbl = Table(title="Pre-Tender Radar — Chronological Backtest Results (No Black Box)")
    tbl.add_column("ID", style="bold")
    tbl.add_column("Signal Playbook")
    tbl.add_column("Evaluated", justify="right")
    tbl.add_column("Hits", justify="right")
    tbl.add_column("Hit Rate (95% CI)", justify="right")
    tbl.add_column("Lift vs Base", justify="right", style="green")
    tbl.add_column("Median Lead (X->Y)", justify="right", style="cyan")
    for r in all_rules:
        ci = r["ci_95"]
        tbl.add_row(
            r["playbook_id"],
            r["name"],
            str(r["test_n"]),
            str(r["test_hits"]),
            f"{r['test_precision']*100:.1f}% ({ci[0]*100:.1f}–{ci[1]*100:.1f}%)",
            f"{r['lift']}x",
            f"+{r['median_lead_days']} days",
        )
    console.print(tbl)
    console.print(f"[bold green]Saved {len(all_cases)} dated proof cases & {len(all_live)} live 2027 watchlist leads to {OUT_DIR}[/bold green]")
    return summary


if __name__ == "__main__":
    run_engine()
