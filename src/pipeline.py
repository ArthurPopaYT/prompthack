"""Supplier pipeline data for the viewer's "What does your company sell?" bar and the Art. 40 brief.

* SUPPLIER_LEXICON / COUNTRY_LEXICON: explicit, editable term lists (no model). The viewer matches them in the
  browser, so every mapped CPV division shows the exact word that triggered it.
* load_open_list(): the 1,208 open no-winner procedures (analysis/results/cancel_radar_now.csv), compact rows.
* build_comparables(): dated "failed with 0 bids -> same buyer re-ran it" pairs from the local TED corpus, using the
  same title-match rule as analysis/cancel_test.py (same buyer + CPV division, token Jaccard >= 0.4 and >= 2 shared
  words, re-run 14-274 days later).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, FrozenSet, List

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
OPEN_LIST_PATH = ROOT_DIR / "analysis" / "results" / "cancel_radar_now.csv"
PIN_BT127_PATH = ROOT_DIR / "analysis" / "results" / "pin_bt127_radar_now.csv"
BT144_RATES_PATH = ROOT_DIR / "analysis" / "results" / "bt144_rates.csv"
DETAILS_PATH = ROOT_DIR / "outputs" / "notice_details.json"
TED_PATH = ROOT_DIR / "data" / "ted_notices.parquet"

# term -> CPV divisions. Terms of 5+ characters also match longer words ("batter" -> "batteries");
# shorter terms must be the whole word (optionally plural "s"), so "bus" does not match "business".
SUPPLIER_LEXICON: Dict[str, List[str]] = {
    # Medical, lab, chemicals
    "medical": ["33"], "medtech": ["33"], "hospital": ["33"], "imaging": ["33"], "x-ray": ["33"], "xray": ["33"],
    "mri": ["33"], "ultrasound": ["33"], "radiolog": ["33"], "surgical": ["33"], "diagnostic": ["33"], "dental": ["33"],
    "pharmac": ["33"], "medicine": ["33"], "syringe": ["33"], "patient monitor": ["33"],
    "laboratory": ["38"], "lab": ["38"], "microscop": ["38"], "analyser": ["38"], "analyzer": ["38"],
    "instrument": ["38"], "measuring": ["38"], "spectrom": ["38"], "sensor": ["38"], "optical": ["38"],
    "reagent": ["33", "24"], "chemical": ["24"],
    # IT, software, hardware, telecom
    "cloud": ["72"], "software development": ["72"], "it consulting": ["72"], "it services": ["72"], "devops": ["72"],
    "hosting": ["72"], "data platform": ["72"], "analytics": ["72"], "cyber": ["72"], "information security": ["72"],
    "security consulting": ["72", "79"], "penetration test": ["72"], "ai": ["72"], "machine learning": ["72"],
    "systems integration": ["72"], "web development": ["72"], "it support": ["72"],
    "software": ["48"], "saas": ["48", "72"], "licen": ["48"], "erp": ["48"], "crm": ["48"], "information system": ["48"],
    "computer": ["30"], "laptop": ["30"], "server": ["30"], "hardware": ["30"], "printer": ["30"],
    "telecom": ["32", "64"], "radio": ["32"], "network equipment": ["32"], "audio": ["32"], "video": ["32"],
    "broadband": ["64"],
    # Construction, engineering, energy, electrical
    "construction": ["45"], "building work": ["45"], "renovation": ["45"], "civil engineering": ["45", "71"],
    "road": ["45"], "bridge": ["45"], "roofing": ["45"], "plumbing": ["45"], "hvac": ["45"],
    "architect": ["71"], "engineering design": ["71"], "engineering consult": ["71"], "surveying": ["71"],
    "urban planning": ["71"],
    "energy": ["09"], "electricity": ["09"], "fuel": ["09"], "heating": ["09"], "solar": ["09", "31"],
    "batter": ["31"], "lighting": ["31"], "cable": ["31"], "electrical": ["31"], "charging": ["31"], "generator": ["31"],
    # Vehicles, transport
    "vehicle": ["34"], "bus": ["34"], "truck": ["34"], "car": ["34"], "bicycle": ["34"], "boat": ["34"],
    "transport services": ["60"], "taxi": ["60"], "freight": ["60", "63"], "logistics": ["63"],
    # Services
    "consulting": ["79"], "consultancy": ["79"], "advisory": ["79"], "legal": ["79"], "audit": ["79"],
    "recruitment": ["79"], "marketing": ["79"], "translation": ["79"], "event": ["79"], "guarding": ["79"],
    "security guard": ["79"],
    "cleaning": ["90"], "waste": ["90"], "recycling": ["90"], "sewage": ["90"], "pest control": ["90"],
    "maintenance": ["50"], "repair": ["50"], "installation": ["51"],
    "catering": ["55", "15"], "food": ["15"], "canteen": ["55"], "restaurant": ["55"],
    "training": ["80"], "education": ["80"], "e-learning": ["80", "72"],
    "health care": ["85"], "healthcare": ["85"], "home care": ["85"], "elderly care": ["85"], "social care": ["85"],
    "nursing": ["85"], "ivf": ["85"], "fertility": ["85"],
    "insurance": ["66"], "banking": ["66"], "financial services": ["66"],
    "research": ["73"], "r&d": ["73"],
    "printing": ["22"], "publishing": ["22"],
    "clothing": ["18"], "workwear": ["18"], "uniform": ["18"], "protective": ["18", "35"],
    "furniture": ["39"], "textile": ["39"],
    "machinery": ["42"], "cnc": ["42"], "pump": ["42"],
    "security equipment": ["35"], "cctv": ["35", "32"], "surveillance": ["35", "32"], "fire safety": ["35"],
    "fire alarm": ["35"], "firefight": ["35"], "drone": ["35"], "defence": ["35"], "defense": ["35"],
    "sports": ["37"], "playground": ["37"],
    "real estate": ["70"], "property management": ["70"],
    "agricultur": ["03"], "forestry": ["77", "03"], "landscaping": ["77"], "gardening": ["77"],
}

NORDICS = ["FIN", "SWE", "NOR", "DNK"]
COUNTRY_LEXICON: Dict[str, List[str]] = {
    "nordic": NORDICS, "scandinavia": ["SWE", "NOR", "DNK"],
    "finland": ["FIN"], "finnish": ["FIN"], "suomi": ["FIN"], "helsinki": ["FIN"], "espoo": ["FIN"],
    "tampere": ["FIN"], "turku": ["FIN"], "oulu": ["FIN"],
    "sweden": ["SWE"], "swedish": ["SWE"], "sverige": ["SWE"], "stockholm": ["SWE"], "gothenburg": ["SWE"],
    "göteborg": ["SWE"], "malmö": ["SWE"], "uppsala": ["SWE"],
    "norway": ["NOR"], "norwegian": ["NOR"], "norge": ["NOR"], "oslo": ["NOR"], "bergen": ["NOR"],
    "denmark": ["DNK"], "danish": ["DNK"], "danmark": ["DNK"], "copenhagen": ["DNK"], "københavn": ["DNK"],
    "aarhus": ["DNK"],
    "netherlands": ["NLD"], "dutch": ["NLD"], "holland": ["NLD"],
    "italy": ["ITA"], "italian": ["ITA"], "estonia": ["EST"], "estonian": ["EST"],
    # Recognize non-Nordic European places so a typed country never falls through to the Nordic corpus.
    "germany": ["DEU"], "german": ["DEU"], "deutschland": ["DEU"], "france": ["FRA"], "french": ["FRA"],
    "united kingdom": ["GBR"], "uk": ["GBR"], "britain": ["GBR"], "british": ["GBR"], "england": ["GBR"],
    "scotland": ["GBR"], "wales": ["GBR"], "northern ireland": ["GBR"],
    "ireland": ["IRL"], "irish": ["IRL"], "spain": ["ESP"], "spanish": ["ESP"], "portugal": ["PRT"],
    "portuguese": ["PRT"], "belgium": ["BEL"], "belgian": ["BEL"], "luxembourg": ["LUX"],
    "austria": ["AUT"], "austrian": ["AUT"], "switzerland": ["CHE"], "swiss": ["CHE"], "poland": ["POL"],
    "polish": ["POL"], "czechia": ["CZE"], "czech republic": ["CZE"], "slovakia": ["SVK"],
    "slovak": ["SVK"], "slovenia": ["SVN"], "slovenian": ["SVN"], "croatia": ["HRV"], "croatian": ["HRV"],
    "hungary": ["HUN"], "hungarian": ["HUN"], "romania": ["ROU"], "romanian": ["ROU"], "bulgaria": ["BGR"],
    "bulgarian": ["BGR"], "greece": ["GRC"], "greek": ["GRC"], "cyprus": ["CYP"], "malta": ["MLT"],
    "lithuania": ["LTU"], "latvia": ["LVA"], "iceland": ["ISL"], "serbia": ["SRB"], "ukraine": ["UKR"],
    "turkey": ["TUR"], "t\u00fcrkiye": ["TUR"], "albania": ["ALB"], "montenegro": ["MNE"],
    "north macedonia": ["MKD"], "bosnia and herzegovina": ["BIH"], "moldova": ["MDA"],
    "berlin": ["DEU"], "munich": ["DEU"], "m\u00fcnchen": ["DEU"], "hamburg": ["DEU"],
    "paris": ["FRA"], "lyon": ["FRA"], "marseille": ["FRA"], "london": ["GBR"], "manchester": ["GBR"],
    "edinburgh": ["GBR"], "glasgow": ["GBR"], "brussels": ["BEL"], "warsaw": ["POL"], "madrid": ["ESP"],
    "barcelona": ["ESP"], "rome": ["ITA"], "milan": ["ITA"], "dublin": ["IRL"], "prague": ["CZE"],
    "vienna": ["AUT"], "zurich": ["CHE"], "geneva": ["CHE"], "lisbon": ["PRT"],
}

STOP = set(
    "og och ja and of the for af til av i på pa till hankinta udbud upphandling anskaffelse rammeavtale ramavtal "
    "rammeaftale puitejärjestely framework agreement agreements contract procurement services service tjenester "
    "tjänster palvelut ydelser levering leverans delivery 2023 2024 2025 2026 2027 the".split()
)


def _toks(title: Any) -> FrozenSet[str]:
    t = str(title).split(" – ")[-1].lower()
    return frozenset(w for w in re.findall(r"[a-zåäöæøü]{3,}", t) if w not in STOP)


def load_bt144_rates() -> Dict[str, float]:
    """Historical 9-month re-run rate per TED BT-144 non-award reason code (n=4,762 Nordic procedures)."""
    if not BT144_RATES_PATH.is_file():
        return {}
    df = pd.read_csv(BT144_RATES_PATH)
    return {str(r.reason): float(r.hit_rate) for r in df.itertuples(index=False)}


def load_open_list() -> List[List[Any]]:
    """[pub_date, country, buyer, cpv_div, title, value, currency, ted_ref, bt144_code, bt144_rate] for every open no-winner procedure."""
    if not OPEN_LIST_PATH.is_file():
        return []
    rates = load_bt144_rates()
    details: Dict[str, Any] = {}
    if DETAILS_PATH.is_file():
        try:
            import json
            details = (json.loads(DETAILS_PATH.read_text(encoding="utf-8")) or {}).get("notices") or {}
        except Exception:
            details = {}
    df = pd.read_csv(OPEN_LIST_PATH)
    rows = []
    for r in df.itertuples(index=False):
        value = float(r.value) if pd.notna(r.value) else None
        nid = str(r.nid)
        reason = str((details.get(nid) or {}).get("non_award_reason") or "unstated")
        rate = round(float(rates.get(reason, 0.216)), 4)
        rows.append([
            str(r.pub), str(r.country), str(r.buyer), str(int(r.div)).zfill(2), str(r.title_short),
            round(value) if value is not None else None, str(r.currency) if pd.notna(r.currency) else None, nid,
            reason, rate,
        ])
    return rows


def load_pin_bt127_list() -> List[List[Any]]:
    """[pin_pub, planned_date, country, buyer, cpv_div, title, value, currency, ted_ref] for upcoming BT-127 PINs."""
    if not PIN_BT127_PATH.is_file():
        return []
    df = pd.read_csv(PIN_BT127_PATH)
    rows = []
    for r in df.itertuples(index=False):
        value = float(r.value) if pd.notna(r.value) else None
        rows.append([
            str(r.pub), str(r.planned), str(r.country), str(r.buyer), str(int(r.div)).zfill(2), str(r.title_short),
            round(value) if value is not None else None, str(r.currency) if pd.notna(r.currency) else None, str(r.pin),
        ])
    return rows


def build_comparables() -> List[Dict[str, Any]]:
    """Dated 0-bid result -> re-run call pairs (same buyer, CPV division, similar title, 14-274 days later)."""
    if not TED_PATH.is_file():
        return []
    df = pd.read_parquet(TED_PATH, columns=["pub_number", "pub_date", "notice_type", "buyer_key", "buyer_name",
                                            "country", "cpv_div", "title", "bid_count"])
    df["dt"] = pd.to_datetime(df["pub_date"], errors="coerce")
    fails = df[df.notice_type.isin(["can-standard", "can-social"]) & (df.bid_count == 0)].copy()
    calls = df[df.notice_type.isin(["cn-standard", "cn-social"])].copy()
    fails["tok"] = fails.title.map(_toks)
    calls["ctok"] = calls.title.map(_toks)
    m = fails.merge(
        calls[["pub_number", "buyer_key", "cpv_div", "dt", "ctok", "title"]].rename(
            columns={"pub_number": "rerun_ref", "dt": "rerun_dt", "title": "rerun_title"}),
        on=["buyer_key", "cpv_div"],
    )
    m["lag_days"] = (m.rerun_dt - m.dt).dt.days
    m = m[(m.lag_days >= 14) & (m.lag_days <= 274)]
    keep = [len(a & b) >= 2 and len(a & b) / max(len(a | b), 1) >= 0.4 for a, b in zip(m.tok, m.ctok)]
    m = m[keep].sort_values("lag_days").drop_duplicates("pub_number")
    out = []
    for r in m.sort_values("dt", ascending=False).itertuples(index=False):
        out.append({
            "div": str(r.cpv_div), "country": r.country, "buyer": r.buyer_name,
            "fail_ref": r.pub_number, "fail_date": r.pub_date, "fail_title": str(r.title).split(" – ")[-1][:120],
            "rerun_ref": r.rerun_ref, "rerun_date": r.rerun_dt.strftime("%Y-%m-%d"),
            "rerun_title": str(r.rerun_title).split(" – ")[-1][:120], "lag_days": int(r.lag_days),
        })
    return out


def pipeline_payload() -> Dict[str, Any]:
    from src.entities import CPV_SHORT_LABELS

    return {
        "lexicon": SUPPLIER_LEXICON,
        "countries": COUNTRY_LEXICON,
        "nordic_open_list_countries": NORDICS,
        "cpv_labels": CPV_SHORT_LABELS,
        "open_list": load_open_list(),
        "open_list_source": str(OPEN_LIST_PATH.relative_to(ROOT_DIR)).replace("\\", "/"),
        "upcoming_pins": load_pin_bt127_list(),
        "upcoming_pins_source": str(PIN_BT127_PATH.relative_to(ROOT_DIR)).replace("\\", "/"),
        "bt144_rates": load_bt144_rates(),
        "comparables": build_comparables(),
    }

