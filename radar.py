"""CLI & Local Live Demo Server for Pre-Tender Radar (SignalBefore).

Commands:
  uv run python radar.py build         # Re-run rule discovery, backtesting & compile HTML viewer
  uv run python radar.py summary       # Show scorecard, top backtested X->Y proofs & live 2027 leads
  uv run python radar.py scan <buyer>  # Live real-time query against TED API + GitHub + CORDIS for ANY buyer
  uv run python radar.py serve         # Serve viewer + live /api/scan endpoint on http://127.0.0.1:8765
"""
from __future__ import annotations

import argparse
import hmac
import json
import mimetypes
import re
import secrets
import sys
import urllib.parse
from http.cookies import SimpleCookie
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import pandas as pd
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from src.build_viewer import build_viewer_html, viewer_is_current
from src.engine import build_supplier_playbook, clean_display_title, run_engine
from src.entities import cpv_label, cpv_short_label, strip_accents
from src.ingest import fetch_ted_query
from src.notice_details import enrich_notices, get_notice_details, lead_pub_numbers, load_details
from src.pipeline import load_bt144_rates, load_open_list
from src.maritime_agent import (
    chat_watchdog,
    deploy_profile_watchdog,
    deploy_watchdog,
    get_watchdog_status,
    load_memory_snapshot,
    memory_watchdog,
    save_maritime_key,
    snapshot_memory,
    sweep_watchdog,
    upgrade_runner,
)

console = Console()
ROOT_DIR = Path(__file__).resolve().parent
OUT_DIR = ROOT_DIR / "outputs"
VIEWER_DIR = ROOT_DIR / "viewer"
DATA_DIR = ROOT_DIR / "data"
SCAN_CACHE_DIR = OUT_DIR / "scan_cache"
LIVE_SCAN_TIME_LIMIT_S = 12.0
# Same buyers as the preset buttons in the viewer's Live Scan tab.
DEMO_BUYERS = ["Turun kaupunki", "Region Stockholm", "Helsingin kaupunki", "HUS", "PagoPA", "Västra Götalandsregionen"]
OFFLINE_MODE = False
SERVER_SESSIONS: Dict[str, str] = {}


_SCAN_STOP = set(
    "og och ja and of the for af til av i på pa till hankinta udbud upphandling anskaffelse rammeavtale ramavtal "
    "rammeaftale puitejärjestely framework agreement agreements contract procurement services service tjenester "
    "tjänster palvelut ydelser levering leverans delivery 2023 2024 2025 2026 2027 the".split()
)

_BT144_LABEL = {
    "one-admis": "only 1 admissible tender (~25.5% 9-mo re-run, 5.7×)",
    "tch-pr-error": "buyer procedural/doc error (~25.1% 9-mo re-run, 5.6×)",
    "rev-buyer": "buyer review decision (~25.4% 9-mo re-run, 5.7×)",
    "rev-body": "review-body decision (~25.0% 9-mo re-run, 5.6×)",
    "all-rej": "all tenders inadmissible (~21.1% 9-mo re-run, 4.7×)",
    "chan-need": "buyer revised need (~24.5% 9-mo re-run, 5.5×)",
    "ins-fund": "insufficient funds (~20.9% 9-mo re-run, 4.7×)",
    "no-rece": "0 tenders received (~16.4% 9-mo re-run, 3.7×)",
    "mixed": "multiple lot failure codes (~32.8% 9-mo re-run, 7.3×)",
}


# Plain-language names for TED BT-144 non-award reasons, shown on screen instead of the codes.
_BT144_PLAIN = {
    "one-admis": "only one valid bid", "tch-pr-error": "buyer's procedural error", "rev-buyer": "buyer reversed the award after a complaint",
    "rev-body": "review body overturned it", "all-rej": "all bids rejected", "chan-need": "buyer's needs changed",
    "ins-fund": "not enough funding", "no-rece": "no bids received", "no-signed": "winner refused to sign",
    "mixed": "different reasons per lot", "other": "other reason", "unstated": "no reason stated", "unpublished": "no reason stated",
}


def _scan_toks(title: Any) -> frozenset[str]:
    t = str(title or "").split(" – ")[-1].lower()
    return frozenset(w for w in re.findall(r"[a-zåäöæøü]{3,}", t) if w not in _SCAN_STOP)


def _title_similar(a: frozenset[str], b: frozenset[str]) -> bool:
    inter = len(a & b)
    return inter >= 2 and (inter / max(len(a | b), 1)) >= 0.4


def live_buyer_scan(buyer_query: str) -> Dict[str, Any]:
    """Query live TED v3 API newest-first for any European buyer using ONLY placebo-validated Use rules."""
    q_clean = buyer_query.replace('"', "").strip()
    if not q_clean:
        return {"query": "", "notices_scanned": 0, "signals": [], "historical_proofs": []}

    # Pull newest 250 notices + targeted clos-nw and pin-only history so large buyers (e.g. VGR, Region Stockholm)
    # never miss Nov 2026 leads or historical 2024-2025 re-run pairs.
    queries = [
        f'buyer-name ~ "{q_clean}" AND PD >= 20240101 SORT BY publication-date DESC',
        f'buyer-name ~ "{q_clean}" AND BT-142-LotResult = clos-nw AND PD >= 20240101 SORT BY publication-date DESC',
        f'buyer-name ~ "{q_clean}" AND notice-type = pin-only AND PD >= 20240101 SORT BY publication-date DESC',
    ]
    seen_pubs: Dict[str, Dict[str, Any]] = {}
    with httpx.Client(timeout=10.0, follow_redirects=True) as client:
        for idx_q, tq in enumerate(queries):
            cap = 250 if idx_q == 0 else 80
            for r in fetch_ted_query(client, tq, max_notices=cap, tag="live-scan"):
                seen_pubs.setdefault(r["pub_number"], r)

    rows = list(seen_pubs.values())
    if not rows:
        return {"query": q_clean, "notices_scanned": 0, "signals": [], "historical_proofs": []}

    df = pd.DataFrame(rows)
    df["dt"] = pd.to_datetime(df["pub_date"], errors="coerce")
    df = df[df["dt"].notna()].sort_values("dt", ascending=False).copy()
    df["tok"] = df["title"].map(_scan_toks)

    calls = df[df["notice_type"].str.startswith("cn", na=False)].copy()
    findings: List[Dict[str, Any]] = []
    today = pd.Timestamp("2026-11-29")
    bt144_rates = load_bt144_rates()

    # 1. PROVEN RULE #1 (Use · 4.8x): Procedure closed with no winner (BT-142 = clos-nw, PB-08)
    nw_mask = (df["is_no_winner"] == True) | (df["notice_type"].isin(["can-standard", "can-social"]) & (df["bid_count"] == 0))  # noqa: E712
    recent_nw = df[nw_mask & (df["dt"] >= today - pd.Timedelta(days=250))].copy()
    for row in recent_nw.itertuples():
        win_end_dt = row.dt + pd.Timedelta(days=274)
        if win_end_dt <= today + pd.Timedelta(days=7) or not row.cpv_div:
            continue
        later_calls = calls[(calls["cpv_div"] == row.cpv_div) & (calls["dt"] > row.dt)]
        if any(_title_similar(row.tok, ct) for ct in later_calls["tok"]):
            continue
        reason_code = getattr(row, "non_award_reason", "") or ("no-rece" if row.bid_count == 0 else "")
        reason_desc = _BT144_LABEL.get(reason_code, "closed with no winner (21.6% 9-mo re-run, 4.8×)")
        # Show the measured re-run rate for THIS failure reason (analysis/results/bt144_rates.csv), not the pooled 4.8×.
        rate_key = reason_code if reason_code in bt144_rates else "unstated"
        reason_rate = bt144_rates.get(rate_key)
        reason_plain = _BT144_PLAIN.get(reason_code or "unstated", "no reason stated")
        val_str = f" · {getattr(row, 'currency', '') or 'EUR'} {int(row.total_value_eur):,}".strip() if pd.notna(row.total_value_eur) and row.total_value_eur else ""
        win_start = max(today, row.dt + pd.Timedelta(days=14)).strftime("%Y-%m-%d")
        win_end = win_end_dt.strftime("%Y-%m-%d")
        findings.append(
            {
                "playbook_id": "PB-08",
                "rule_badge": f"Use · ~{reason_rate:.0%} come back" if reason_rate else "Use · failed tender",
                "pub_number": row.pub_number,
                "playbook_name": "Procedure Closed With No Winner (BT-142 = clos-nw)",
                "buyer_name": row.raw_buyer,
                "country": row.country,
                "signal_date": row.pub_date,
                "signal_title": f"Failed, {reason_plain}: {row.title}",
                "signal_short": f"Failed, {reason_plain}: {clean_display_title(row.title, 60)}",
                "signal_url": row.ted_url,
                "predicted_category": cpv_label(row.cpv_div),
                "category_short": cpv_short_label(row.cpv_div),
                "expected_window": f"{win_start} to {win_end}",
                "trace": [
                    f"TED {row.pub_number} closed on {row.pub_date}{val_str} with no winner ({reason_desc}).",
                    "No title-matched replacement call has been published yet; open for EU Directive 2014/24/EU Art. 40 market dialogue.",
                ],
                "playbook": build_supplier_playbook("PB-08", row.raw_buyer, row.cpv_div, (14, 274), signal_summary=row.title),
            }
        )

    # 2. PROVEN RULE #2 (Use · 1.96x): Planning notice with future stated BT-127 launch date (PB-07)
    pins = df[(df["notice_type"] == "pin-only") & df["planned_date"].notna()].copy()
    if not pins.empty:
        pins["planned_dt"] = pd.to_datetime(pins["planned_date"], errors="coerce")
        open_pins = pins[pins["planned_dt"].notna() & (pins["planned_dt"] >= today) & (pins["planned_dt"] <= today + pd.Timedelta(days=365))]
        for row in open_pins.sort_values("planned_dt").itertuples():
            if not row.cpv_div:
                continue
            later_calls = calls[(calls["cpv_div"] == row.cpv_div) & (calls["dt"] > row.dt)]
            if any(_title_similar(row.tok, ct) for ct in later_calls["tok"]):
                continue
            win_start = max(today, row.planned_dt - pd.Timedelta(days=7)).strftime("%Y-%m-%d")
            win_end = (row.planned_dt + pd.Timedelta(days=30)).strftime("%Y-%m-%d")
            findings.append(
                {
                    "playbook_id": "PB-07",
                    "rule_badge": "Use · 1.96× lift",
                    "pub_number": row.pub_number,
                    "playbook_name": "Planning Notice Stated Launch Date (PIN BT-127)",
                    "buyer_name": row.raw_buyer,
                    "country": row.country,
                    "signal_date": row.pub_date,
                    "signal_title": f"Planned launch {row.planned_date} (prior notice): {row.title}",
                    "signal_short": f"Planned launch {row.planned_date}: {clean_display_title(row.title, 58)}",
                    "signal_url": row.ted_url,
                    "predicted_category": cpv_label(row.cpv_div),
                    "category_short": cpv_short_label(row.cpv_div),
                    "expected_window": f"{win_start} to {win_end}",
                    "trace": [
                        f"PIN {row.pub_number} (published {row.pub_date}) states planned call launch date BT-127 = {row.planned_date}.",
                        "16.6% vs 8.5% placebo (1.96× lift across 4,396 Nordic PINs) publish a title-matched call within [-7d, +30d] of BT-127.",
                    ],
                    "playbook": build_supplier_playbook("PB-07", row.raw_buyer, row.cpv_div, (14, 180), signal_summary=row.title),
                }
            )

    # 3. PROVEN RULE #3 (Use · 2.75x): Insurance / financial services contract end date (CPV 66)
    ins_awards = df[df["notice_type"].str.startswith("can", na=False) & (df["cpv_div"] == "66") & df["end_date"].notna()].copy()
    if not ins_awards.empty:
        ins_awards["end_dt"] = pd.to_datetime(ins_awards["end_date"], errors="coerce")
        upcoming_ins = ins_awards[ins_awards["end_dt"].notna() & (ins_awards["end_dt"] >= today + pd.Timedelta(days=60)) & (ins_awards["end_dt"] <= today + pd.Timedelta(days=540))]
        for row in upcoming_ins.drop_duplicates(["buyer_key", "cpv_div"]).itertuples():
            win_start = max(today, row.end_dt - pd.Timedelta(days=180)).strftime("%Y-%m-%d")
            win_end = (row.end_dt + pd.Timedelta(days=60)).strftime("%Y-%m-%d")
            findings.append(
                {
                    "playbook_id": "CPV-66",
                    "rule_badge": "Use · 2.75× lift",
                    "pub_number": row.pub_number,
                    "playbook_name": "Insurance Contract End Date (CPV 66)",
                    "buyer_name": row.raw_buyer,
                    "country": row.country,
                    "signal_date": row.pub_date,
                    "signal_title": f"Insurance contract ends {row.end_date}: {row.title}",
                    "signal_short": f"Insurance contract ends {row.end_date}: {clean_display_title(row.title, 52)}",
                    "signal_url": row.ted_url,
                    "predicted_category": cpv_label("66"),
                    "category_short": cpv_short_label("66"),
                    "expected_window": f"{win_start} to {win_end}",
                    "trace": [
                        f"Insurance/finance award {row.pub_number} carries contract end date {row.end_date}.",
                        "CPV 66 contract end dates beat matched country+quarter placebos 2.75× across all held-out splits.",
                    ],
                    "playbook": build_supplier_playbook("PB-05", row.raw_buyer, "66", (60, 180), incumbent_info=row.winner_name, signal_summary=row.title),
                }
            )

    # 4. Confirmed historical Date X -> Date Y pairs for THIS buyer from proven mechanisms (no_winner -> re-run & PIN -> call)
    historical_proofs: List[Dict[str, Any]] = []
    seen_pair_refs: set[str] = set()
    for row in df[nw_mask].sort_values("dt", ascending=False).itertuples():
        sub = calls[(calls["cpv_div"] == row.cpv_div) & (calls["dt"] >= row.dt + pd.Timedelta(days=14)) & (calls["dt"] <= row.dt + pd.Timedelta(days=274))]
        if sub.empty:
            continue
        title_hits = [c for c in sub.itertuples() if _title_similar(row.tok, c.tok)]
        chosen = title_hits[0] if title_hits else sub.iloc[-1]
        c_pub = chosen.pub_date if hasattr(chosen, "pub_date") else chosen["pub_date"]
        c_num = chosen.pub_number if hasattr(chosen, "pub_number") else chosen["pub_number"]
        c_tit = chosen.title if hasattr(chosen, "title") else chosen["title"]
        c_url = chosen.ted_url if hasattr(chosen, "ted_url") else chosen["ted_url"]
        c_dt = chosen.dt if hasattr(chosen, "dt") else chosen["dt"]
        if row.pub_number not in seen_pair_refs:
            seen_pair_refs.add(row.pub_number)
            historical_proofs.append(
                {
                    "rule": "Re-run (same tender)" if title_hits else "Related call (same category, not proof)",
                    "signal_date": row.pub_date,
                    "signal_ref": row.pub_number,
                    "signal_url": row.ted_url,
                    "tender_date": c_pub,
                    "tender_ref": c_num,
                    "tender_title": clean_display_title(c_tit, 85),
                    "tender_url": c_url,
                    "lead_days": int((c_dt - row.dt).days),
                }
            )
    if len(historical_proofs) < 6:
        for row in df[df["notice_type"] == "pin-only"].sort_values("dt", ascending=False).itertuples():
            sub = calls[(calls["cpv_div"] == row.cpv_div) & (calls["dt"] >= row.dt + pd.Timedelta(days=14)) & (calls["dt"] <= row.dt + pd.Timedelta(days=274))]
            title_hits = [c for c in sub.itertuples() if _title_similar(row.tok, c.tok)]
            if title_hits and row.pub_number not in seen_pair_refs:
                chosen = title_hits[0]
                seen_pair_refs.add(row.pub_number)
                historical_proofs.append(
                    {
                        "rule": "Planned launch → call (same tender)",
                        "signal_date": row.pub_date,
                        "signal_ref": row.pub_number,
                        "signal_url": row.ted_url,
                        "tender_date": chosen.pub_date,
                        "tender_ref": chosen.pub_number,
                        "tender_title": clean_display_title(chosen.title, 85),
                        "tender_url": chosen.ted_url,
                        "lead_days": int((chosen.dt - row.dt).days),
                    }
                )
            if len(historical_proofs) >= 6:
                break

    return {
        "query": q_clean,
        "notices_scanned": len(df),
        "signals": findings[:10],
        # True re-runs (title match) first; same-category calls are context, not proof.
        "historical_proofs": sorted(historical_proofs, key=lambda p: "not proof" in p["rule"])[:6],
    }


def _cache_path(buyer_query: str) -> Path:
    slug = re.sub(r"[^a-z0-9]+", "-", strip_accents(buyer_query).lower()).strip("-") or "empty"
    return SCAN_CACHE_DIR / f"{slug}.json"


def _read_scan_cache(buyer_query: str) -> Optional[Dict[str, Any]]:
    path = _cache_path(buyer_query)
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    data["cached"] = True
    return data


def _read_demo_scan_cache(buyer_query: str) -> Optional[Dict[str, Any]]:
    demo_path = OUT_DIR / "demo_scan_cache.json"
    try:
        demo = json.loads(demo_path.read_text(encoding="utf-8"))
        result = demo.get("buyers", {}).get(buyer_query.casefold())
        return dict(result) if isinstance(result, dict) else None
    except (OSError, json.JSONDecodeError, AttributeError):
        return None


def cached_buyer_scan(buyer_query: str, offline: bool = False, time_limit_s: float = LIVE_SCAN_TIME_LIMIT_S) -> Dict[str, Any]:
    """Live TED scan with a hard time limit; on timeout, error or an empty result, return saved scan cache or demo snapshot.

    Every successful live scan (notices_scanned > 0) is saved to outputs/scan_cache/<buyer>.json.
    """
    q_clean = buyer_query.replace('"', "").strip()
    live: Optional[Dict[str, Any]] = None
    error = ""
    if not offline and q_clean:
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            live = pool.submit(live_buyer_scan, q_clean).result(timeout=time_limit_s)
        except FutureTimeout:
            error = f"TED API did not answer within {time_limit_s:.0f}s"
        except Exception as exc:  # network, TED schema or parsing errors
            error = f"TED API error: {exc}"
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    if live and live.get("notices_scanned", 0) > 0:
        now_utc_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        live["cached"] = False
        live["cached_at"] = None
        live["cache_status"] = "live"
        live["cache_as_of"] = now_utc_str
        SCAN_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        saved = dict(live, cached_at=now_utc_str)
        _cache_path(q_clean).write_text(json.dumps(saved, ensure_ascii=False, indent=2), encoding="utf-8")
        return live

    # Fallback order: a saved per-buyer scan that has open signals, then the dated demo snapshot,
    # then a saved per-buyer scan even if it has 0 signals (still an honest "nothing open" answer).
    cached = _read_scan_cache(q_clean)
    demo_result = _read_demo_scan_cache(q_clean)
    if cached and (cached.get("signals") or not (demo_result and demo_result.get("signals"))):
        cached["cache_status"] = "cached"
        cached["cache_as_of"] = cached.get("cached_at")
        cached["fallback_reason"] = "offline mode" if offline else (error or "live TED scan returned no notices")
        if error:
            cached["error"] = error
        return cached

    if demo_result:
        demo_result["cached"] = True
        demo_result["cached_at"] = demo_result.get("cache_as_of")
        demo_result["cache_status"] = "saved_demo"
        demo_result["fallback_reason"] = "offline mode" if offline else (error or "saved demo snapshot")
        if error:
            demo_result["error"] = error
        return demo_result

    if live is not None and not error:
        return dict(live, cached=False, cached_at=None, cache_status="live", cache_as_of=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    return {
        "query": q_clean,
        "notices_scanned": 0,
        "signals": [],
        "historical_proofs": [],
        "cached": False,
        "cached_at": None,
        "cache_status": "unavailable",
        "fallback_reason": error or "offline mode, no saved scan for this buyer",
        "error": error,
    }


def cmd_warm_cache(buyers: List[str]) -> None:
    """Pre-fetch and save live scans for the demo buyers, so the stage demo never waits on TED."""
    for b in buyers:
        res = cached_buyer_scan(b, time_limit_s=90.0)
        src = f"saved copy from {res.get('cached_at')}" if res.get("cached") else "live"
        console.print(f"  {b:<22} {res['notices_scanned']:>4} notices · {len(res['signals'])} signals · {src}"
                      + (f" [yellow]({res['fallback_reason']})[/yellow]" if res.get("fallback_reason") else ""))


def cmd_enrich_contacts(refresh: bool = False, include_open: bool = False) -> None:
    """Parse failure reason + organisation-level buyer contact from TED XML for every TED lead (cached for offline).

    include_open also caches every open no-winner procedure, so Art. 40 briefs work offline for all of them.
    """
    watchlist = json.loads((OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8"))
    extra: List[str] = [row[7] for row in load_open_list()] if include_open else []
    sc_path = OUT_DIR / "scorecard.json"
    if sc_path.exists():
        story = json.loads(sc_path.read_text(encoding="utf-8")).get("story") or {}
        if story.get("signal_ref"):
            extra.append(str(story["signal_ref"]))
    pubs = lead_pub_numbers(watchlist, extra)
    console.print(f"[cyan]Reading {len(pubs)} TED notice XMLs (organisation-level contacts only)...[/cyan]")
    res = enrich_notices(pubs, refresh=refresh)
    details = load_details()
    with_reason = sum(1 for p in pubs if details.get(p, {}).get("non_award_reason"))
    with_unit = sum(1 for p in pubs if details.get(p, {}).get("buyer_unit", {}).get("name"))
    console.print(f"  fetched {res['fetched']} new · {res['cached_total']} cached · {with_unit} with buyer unit · "
                  f"{with_reason} with a non-award reason · {len(res['errors'])} errors")
    for pub, err in list(res["errors"].items())[:5]:
        console.print(f"  [yellow]{pub}: {err}[/yellow]")


def local_maritime_demo_alert(agent_name: str) -> Dict[str, Any]:
    """Run the saved maritime persona filters locally, without claiming a cloud sweep."""
    profiles_path = OUT_DIR / "maritime_agents.json"
    watchlist_path = OUT_DIR / "watchlist_live.json"
    try:
        profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
        watchlist = json.loads(watchlist_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"ok": False, "mode": "local_demo", "reply": f"Saved agent profile or lead data is unavailable: {exc}"}
    profile = next((p for p in profiles if p.get("name") == agent_name), None)
    if not profile:
        return {"ok": False, "mode": "local_demo", "reply": f"No saved profile for {agent_name}."}
    countries = set(profile.get("countries", []))
    rules = set(profile.get("rules", []))
    cpvs = set(profile.get("cpvs", []))
    candidates = [
        w for w in watchlist
        if w.get("country") in countries
        and w.get("playbook_id") in rules
        and str(w.get("predicted_cpv", ""))[:2] in cpvs
        and str(w.get("signal_date", "")) <= "2026-11-28"
    ]
    candidates.sort(key=lambda w: (w.get("signal_date", ""), w.get("expected_window_start", "")), reverse=True)
    if not candidates:
        return {"ok": False, "mode": "local_demo", "reply": f"No current saved lead matches {profile.get('label', agent_name)}'s country, rule, and CPV filters."}
    lead = candidates[0]
    alert = {
        "agent_name": profile["name"],
        "agent_label": profile.get("label", profile["name"]),
        "buyer_name": lead["buyer_name"],
        "country": lead["country"],
        "playbook_id": lead["playbook_id"],
        "signal_date": lead["signal_date"],
        "signal_title": lead["signal_title"],
        "signal_url": lead["signal_url"],
        "expected_window_start": lead["expected_window_start"],
        "expected_window_end": lead["expected_window_end"],
        "supplier_playbook": lead.get("supplier_playbook", {}),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    alert_path = OUT_DIR / "maritime_demo_alert.json"
    alert_path.write_text(json.dumps(alert, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "mode": "local_demo", "alert": alert, "reply": "Local demo alert raised from saved structured signals; no Maritime Cloud call was made."}


def offline_maritime_action(action: str, agent_name: str) -> Dict[str, Any]:
    """Serve only local Maritime snapshots while offline; never resolve a key or call a cloud method."""
    status = get_watchdog_status(offline=True)
    snapshot = load_memory_snapshot() or {}
    saved = next((a for a in snapshot.get("agents", []) if a.get("agent") == agent_name), None)
    if action == "status":
        return status
    if action == "memory":
        return {"ok": bool(saved), "mode": "offline_snapshot", "agent_name": agent_name,
                "memory": saved, "read_at": snapshot.get("generated_at"),
                "reply": "Saved local snapshot; no Maritime Cloud request was made."}
    if action == "demo_sweep":
        result = local_maritime_demo_alert(agent_name)
        result["mode"] = "offline_snapshot"
        return result
    return {
        "ok": False,
        "mode": "offline_snapshot",
        "agent_name": agent_name,
        "snapshot": status,
        "memory": saved,
        "snapshot_as_of": snapshot.get("generated_at"),
        "reply": "Offline mode is using saved snapshots. Key changes, deployment, cloud sweeps, and cloud chat are disabled.",
    }


def cmd_summary() -> None:
    summary = json.loads((OUT_DIR / "metrics_summary.json").read_text(encoding="utf-8"))
    rules = json.loads((OUT_DIR / "rules.json").read_text(encoding="utf-8"))
    cases = json.loads((OUT_DIR / "backtest_cases.json").read_text(encoding="utf-8"))
    live = json.loads((OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8"))

    hm = summary["headline_metrics"]
    console.print(
        Panel(
            f"[bold]Corpus:[/bold] {summary['corpus']['ted_notices']:,} TED notices ({summary['corpus']['countries']} countries, {summary['corpus']['distinct_buyers']:,} buyers) "
            f"+ {summary['corpus']['github_gov_repos']:,} Gov GitHub repos + {summary['corpus']['cordis_grants']:,} EU CORDIS grants\n"
            f"[bold]Backtest Proof:[/bold] {hm['confirmed_dated_hits']:,} dated hits across rule-specific chronological tests; inspect each rule's hit rate and baseline below.\n"
            f"[bold]Advance Warning:[/bold] +{hm['median_playbook_lead_days']} days median of rule-level median leads (not a pooled estimate).\n"
            f"[bold]Live 2027 Watchlist:[/bold] {hm['live_2027_watchlist_count']} upcoming public purchases flagged from signals public right now",
            title="SignalBefore — Pre-Tender Intelligence Scorecard",
            border_style="cyan",
        )
    )

    t = Table(title="Sample Backtested Proof Cases (Signal on Date X -> Tender Dropped on Date Y)")
    t.add_column("Rule", style="bold")
    t.add_column("Buyer")
    t.add_column("Date X (Signal)")
    t.add_column("Date Y (Tender)")
    t.add_column("Lead Gained", justify="right", style="green")
    for c in cases[:10]:
        if c.get("outcome") == "miss":
            tender = f"No qualifying tender through {c.get('window_end_date', '')}"
            lead = "MISS"
        else:
            tender = f"{c['tender_date']} ({c['tender_pub_number']})"
            lead = f"+{c['lead_time_days']}d"
        t.add_row(c["playbook_id"], c["buyer_name"][:28], f"{c['signal_date']} ({c['signal_source'][:26]})", tender, lead)
    console.print(t)

    tl = Table(title="Sample Live 2027 Watchlist (Signals Public Today -> Tender Not Yet Published)")
    tl.add_column("Rule", style="bold")
    tl.add_column("Buyer")
    tl.add_column("Public Signal (Date X)")
    tl.add_column("Predicted Category")
    tl.add_column("Expected Window")
    for w in live[:8]:
        tl.add_row(w["playbook_id"], w["buyer_name"][:28], f"{w['signal_date']}: {w['signal_title'][:36]}", w["predicted_category"][:30], f"{w['expected_window_start']} .. {w['expected_window_end']}")
    console.print(tl)


def cmd_scan(buyer: str) -> None:
    console.print(f"[cyan]Scanning live TED v3 feed for buyer matching '{buyer}'...[/cyan]")
    res = cached_buyer_scan(buyer)
    if res.get("cached"):
        console.print(f"[yellow]Showing saved scan from {res.get('cached_at')} ({res.get('fallback_reason')}).[/yellow]")
    console.print(f"Scanned [bold]{res['notices_scanned']}[/bold] notices since 2024 for '{buyer}'.")
    if res.get("historical_proofs"):
        console.print(f"\n[bold green]Past examples for this buyer (X -> Y) ({len(res['historical_proofs'])}):[/bold green]")
        for p in res["historical_proofs"]:
            console.print(f"  • [{p['rule']}] Signal {p['signal_ref']} ({p['signal_date']}) -> Tender {p['tender_ref']} ({p['tender_date']}, +{p['lead_days']}d): {p['tender_title'][:80]}")
    if res["signals"]:
        console.print(f"\n[bold cyan]Live Upcoming Pre-Tender Signals ({len(res['signals'])}):[/bold cyan]")
        for s in res["signals"]:
            console.print(Panel(
                f"[bold]{s['buyer_name']}[/bold] ({s['country']}) — [green]{s['predicted_category']}[/green]\n"
                f"Signal ({s['signal_date']}): {s['signal_title'][:110]}\n"
                f"Link: {s['signal_url']}\n"
                f"Expected Tender Drop: [bold]{s['expected_window']}[/bold]\n"
                f"Trace: {' | '.join(s['trace'])}\n"
                f"Win Strategy ({s['playbook']['strategy_name']}): {s['playbook']['action_steps'][1]}",
                title=f"{s['playbook_id']} — {s['playbook_name']}",
            ))
    else:
        console.print("[yellow]No open un-tendered triggers found in recent window; try another major public buyer (e.g. 'Helsinki', 'HUS', 'Tampere', 'VTT', 'Turku', 'Region Stockholm').[/yellow]")


class DemoHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _json_response(self, payload: Dict[str, Any], status: int = 200, headers: Optional[Dict[str, str]] = None) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _valid_local_host(self) -> bool:
        port = self.server.server_port
        host = (self.headers.get("Host") or "").strip().lower()
        return host in {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _valid_local_origin(self) -> bool:
        if not self._valid_local_host():
            return False
        origin = (self.headers.get("Origin") or "").strip().rstrip("/").lower()
        return origin in {f"http://127.0.0.1:{self.server.server_port}", f"http://localhost:{self.server.server_port}"}

    def _cookie_session_id(self) -> Optional[str]:
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            return None
        morsel = cookie.get("sb_session")
        return morsel.value if morsel else None

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path.startswith("/api/") and not self._valid_local_host():
            self._json_response({"ok": False, "error": "Local Host header required."}, 403)
            return
        if parsed.path == "/api/session":
            request_origin = self.headers.get("Origin")
            if request_origin and not self._valid_local_origin():
                self._json_response({"ok": False, "error": "Request Origin must match the local viewer."}, 403)
                return
            session_id = self._cookie_session_id()
            if not session_id or session_id not in SERVER_SESSIONS:
                session_id = secrets.token_urlsafe(24)
                SERVER_SESSIONS[session_id] = secrets.token_urlsafe(32)
            self._json_response(
                {"token": SERVER_SESSIONS[session_id], "offline": OFFLINE_MODE},
                headers={"Set-Cookie": f"sb_session={session_id}; HttpOnly; SameSite=Strict; Path=/; Max-Age=86400"},
            )
            return
        if parsed.path == "/api/scan":
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0]
            payload = json.dumps(cached_buyer_scan(q, offline=OFFLINE_MODE), ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/notice":
            # Organisation-level notice details for the Art. 40 brief: cache first, live TED fetch on a miss
            # (skipped in --offline mode). Named contact persons are never stored or returned.
            qs = urllib.parse.parse_qs(parsed.query)
            ref = (qs.get("ref") or [""])[0].strip()
            details = get_notice_details(ref, allow_fetch=not OFFLINE_MODE)
            body = {"ok": bool(details), "ref": ref, "details": details,
                    "error": "" if details else ("offline and not cached" if OFFLINE_MODE else "notice not found on TED")}
            payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return

        if parsed.path == "/api/maritime/status":
            self._json_response(get_watchdog_status(offline=OFFLINE_MODE))
            return

        rel = "index.html" if parsed.path in ("/", "/index.html") else parsed.path.lstrip("/")
        fpath = (VIEWER_DIR / rel).resolve()
        if not str(fpath).startswith(str(VIEWER_DIR.resolve())) or not fpath.is_file():
            self.send_response(404)
            self.end_headers()
            return
        ctype = mimetypes.guess_type(str(fpath))[0] or "text/html; charset=utf-8"
        data = fpath.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(data)

    def _drain_small_body(self) -> None:
        try:
            cl = int(self.headers.get("Content-Length") or "0")
            if 0 < cl <= 65536:
                self.rfile.read(cl)
        except Exception:
            pass

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/maritime/action":
            self._drain_small_body()
            self.send_response(404)
            self.end_headers()
            return
        if not self._valid_local_origin():
            self._drain_small_body()
            self._json_response({"ok": False, "error": "Request Origin and Host must match the local viewer."}, 403)
            return
        if self.headers.get_content_type().lower() != "application/json":
            self._drain_small_body()
            self._json_response({"ok": False, "error": "Content-Type must be application/json."}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                self._json_response({"ok": False, "error": "JSON request body is required."}, 400)
                return
            if length > 65536:
                self._json_response({"ok": False, "error": "Request body exceeds 64 KiB."}, 413)
                return
            raw = self.rfile.read(length).decode("utf-8")
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError("JSON body must be an object")
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._json_response({"ok": False, "error": f"Invalid JSON body: {exc}"}, 400)
            return

        session_id = self._cookie_session_id()
        expected_token = SERVER_SESSIONS.get(session_id or "", "")
        supplied_token = str(self.headers.get("X-Session-Token") or "")
        if not expected_token or not hmac.compare_digest(supplied_token, expected_token):
            self._json_response({"ok": False, "error": "Missing or invalid local session token."}, 403)
            return

        action = body.get("action")
        agent_name = str(body.get("agentName") or "watchdog-nordic-cloud")
        if OFFLINE_MODE:
            res = offline_maritime_action(str(action or ""), agent_name)
        elif action == "set_key":
            save_maritime_key(str(body.get("apiKey") or ""))
            res = get_watchdog_status()
        elif action == "demo_sweep":
            res = local_maritime_demo_alert(agent_name)
        elif action == "deploy":
            res = deploy_watchdog(str(body.get("country") or "ALL"), str(body.get("rule") or "ALL"))
        elif action == "memory":
            res = memory_watchdog(agent_name)
        elif action == "deploy_profile":
            res = deploy_profile_watchdog(body.get("profile") or {})
        elif action == "sweep":
            res = sweep_watchdog(agent_name)
        elif action == "chat":
            res = chat_watchdog(str(body.get("message") or ""), agent_name=agent_name)
        else:
            res = {"ok": False, "error": "Unknown action"}
        self._json_response(res)


def cmd_serve(port: int, offline: bool = False) -> None:
    global OFFLINE_MODE, SERVER_SESSIONS
    OFFLINE_MODE = offline
    SERVER_SESSIONS = {}
    if not viewer_is_current():
        console.print("[cyan]Viewer inputs changed; rebuilding viewer/index.html...[/cyan]")
        build_viewer_html()
    server = ThreadingHTTPServer(("127.0.0.1", port), DemoHandler)
    server.daemon_threads = True
    server.block_on_close = False
    console.print(f"[bold green]SignalBefore Demo Server running at http://127.0.0.1:{port}[/bold green]")
    if offline:
        console.print("[yellow]Offline mode: no TED or Maritime network calls; API responses use saved local snapshots.[/yellow]")
    console.print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()


def main() -> None:
    parser = argparse.ArgumentParser(description="SignalBefore — Pre-Tender Intelligence Engine")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("build", help="Run engine + build static HTML viewer")
    sub.add_parser("summary", help="Print backtest scorecard & live watchlist")
    p_scan = sub.add_parser("scan", help="Live TED API scan for any European buyer")
    p_scan.add_argument("buyer", type=str, help="Buyer name query, e.g. 'Helsingin kaupunki' or 'Turku'")
    p_serve = sub.add_parser("serve", help="Run local viewer + live /api/scan endpoint")
    p_serve.add_argument("--port", type=int, default=8765)
    p_serve.add_argument("--offline", action="store_true", help="Disable every remote API call; serve saved local snapshots")
    p_enr = sub.add_parser("enrich-contacts", help="Parse failure reason + buyer contact unit from TED XML for every TED lead")
    p_enr.add_argument("--refresh", action="store_true", help="Re-fetch notices already in outputs/notice_details.json")
    p_enr.add_argument("--open-list", action="store_true", help="Also cache all open no-winner procedures (for offline Art. 40 briefs)")
    p_warm = sub.add_parser("warm-cache", help="Save live scans for the demo buyers to outputs/scan_cache")
    p_warm.add_argument("buyers", nargs="*", help="Buyer queries (default: the viewer's preset buyers)")
    p_mar = sub.add_parser("maritime", help="Inspect, sweep, or chat with the 24/7 Maritime watchdog agents")
    p_mar.add_argument("--status", action="store_true")
    p_mar.add_argument("--deploy", action="store_true")
    p_mar.add_argument("--sweep", action="store_true")
    p_mar.add_argument("--agent", type=str, default="watchdog-nordic-cloud")
    p_mar.add_argument("--chat", type=str, default="")
    p_mar.add_argument("--memory", action="store_true", help="Read /data run history + latest briefing from the agent")
    p_mar.add_argument("--snapshot", action="store_true", help="Save --memory of all 3 agents to outputs/maritime_memory.json")
    p_mar.add_argument("--upgrade-runner", action="store_true", help="Install vm/agent_runner.py on all 3 agents (keeps /data)")

    args = parser.parse_args()
    if args.cmd == "build":
        run_engine()
        build_viewer_html()
    elif args.cmd == "summary":
        cmd_summary()
    elif args.cmd == "scan":
        cmd_scan(args.buyer)
    elif args.cmd == "serve":
        cmd_serve(args.port, offline=args.offline)
    elif args.cmd == "enrich-contacts":
        cmd_enrich_contacts(refresh=args.refresh, include_open=args.open_list)
    elif args.cmd == "warm-cache":
        cmd_warm_cache(args.buyers or DEMO_BUYERS)
    elif args.cmd == "maritime":
        if args.sweep:
            print(json.dumps(sweep_watchdog(args.agent), indent=2, ensure_ascii=False))
        elif args.deploy:
            print(json.dumps(deploy_watchdog(), indent=2, ensure_ascii=False))
        elif args.chat:
            print(json.dumps(chat_watchdog(args.chat, agent_name=args.agent), indent=2, ensure_ascii=False))
        elif args.memory:
            print(json.dumps(memory_watchdog(args.agent), indent=2, ensure_ascii=False))
        elif args.snapshot:
            snap = snapshot_memory()
            for a in snap["agents"]:
                print(f"  {a['agent']:<24} {a.get('runs_total', '?')} runs · {a.get('tracked_on_disk', '?')} tracked · "
                      f"{a.get('briefings_on_disk', '?')} briefings{' · ERROR ' + a['error'] if a.get('error') else ''}")
            print("Saved outputs/maritime_memory.json; rebuild the viewer with: uv run python -m src.build_viewer")
        elif args.upgrade_runner:
            print(json.dumps(upgrade_runner(), indent=2, ensure_ascii=False))
        else:
            print(json.dumps(get_watchdog_status(), indent=2, ensure_ascii=False))
    else:
        cmd_summary()


if __name__ == "__main__":
    main()
