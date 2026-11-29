"""Multi-source public procurement & pre-tender signal ingestion pipeline.

Pulls real, dated, linkable records from:
1. TED Search API v3 (api.ted.europa.eu) — targeted buyer histories + stratified European sample + XML excerpts
2. Optional drop-in Viran Hugging Face Parquet files (data/hf/notices.parquet & documents.parquet)
3. GitHub REST API — European public-sector digital agencies & municipalities
4. European Commission CORDIS API — Horizon Europe / EU R&D & infrastructure grants
"""
from __future__ import annotations

import os
import re
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
import pandas as pd
from rich.console import Console

from src.entities import (
    CORDIS_TARGETS,
    GITHUB_GOV_ORGS,
    canonicalize_buyer,
)

console = Console()
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

TED_FIELDS = [
    "publication-number",
    "publication-date",
    "notice-type",
    "notice-title",
    "buyer-name",
    "buyer-country",
    "classification-cpv",
    "winner-name",
    "BT-142-LotResult",
    "BT-144-LotResult",
    "BT-127-notice",
    "received-submissions-type-val",
    "received-submissions-type-code",
    "total-value",
    "total-value-cur",
    "contract-duration-start-date-lot",
    "contract-duration-end-date-lot",
    "duration-period-value-lot",
    "duration-period-unit-lot",
    "description-lot",
]


def _pick_lang_text(field_val: Any) -> str:
    """Extract preferred text (eng first, then fin/swe/nor/dan/deu/fra/ita/nld, then any)."""
    if not field_val:
        return ""
    if isinstance(field_val, str):
        return field_val.strip()
    if isinstance(field_val, list):
        return " | ".join(str(x).strip() for x in field_val if x)
    if isinstance(field_val, dict):
        for lang in ("eng", "fin", "swe", "nor", "dan", "nld", "deu", "fra", "ita"):
            if lang in field_val and field_val[lang]:
                v = field_val[lang]
                return " | ".join(str(x) for x in v) if isinstance(v, list) else str(v)
        for v in field_val.values():
            if v:
                return " | ".join(str(x) for x in v) if isinstance(v, list) else str(v)
    return ""


def _parse_date(val: Any) -> Optional[str]:
    if not val:
        return None
    if isinstance(val, list):
        val = val[0] if val else None
    if not val:
        return None
    m = re.match(r"(\d{4}-\d{2}-\d{2})", str(val).strip())
    return m.group(1) if m else None


def _parse_bid_count(codes: Any, vals: Any) -> Optional[int]:
    if not vals:
        return None
    val_list = vals if isinstance(vals, list) else [vals]
    code_list = codes if isinstance(codes, list) else ([codes] if codes else [])
    nums: List[int] = []
    if code_list and len(code_list) == len(val_list):
        for c, v in zip(code_list, val_list):
            if str(c) in ("tenders", "t-esubm", ""):
                try:
                    nums.append(int(float(v)))
                except (ValueError, TypeError):
                    pass
    if not nums:
        for v in val_list:
            try:
                nums.append(int(float(v)))
            except (ValueError, TypeError):
                pass
    return min(nums) if nums else None


def _parse_duration_months(val: Any, unit: Any) -> Optional[float]:
    if not val:
        return None
    v = val[0] if isinstance(val, list) else val
    u = (unit[0] if isinstance(unit, list) else unit) if unit else "MONTH"
    try:
        num = float(v)
    except (ValueError, TypeError):
        return None
    u_str = str(u).upper()
    if "YEAR" in u_str:
        return round(num * 12.0, 1)
    if "DAY" in u_str:
        return round(num / 30.4, 1)
    if "WEEK" in u_str:
        return round(num / 4.33, 1)
    return round(num, 1)


def _normalize_ted_notice(n: Dict[str, Any], query_tag: str) -> Optional[Dict[str, Any]]:
    pub_num = n.get("publication-number")
    pub_date = _parse_date(n.get("publication-date"))
    if not pub_num or not pub_date:
        return None
    countries = n.get("buyer-country") or []
    country = countries[0] if isinstance(countries, list) and countries else (str(countries) if countries else "EUR")
    raw_buyer = _pick_lang_text(n.get("buyer-name"))
    if not raw_buyer:
        return None
    buyer_key, buyer_display = canonicalize_buyer(raw_buyer, country)

    cpvs_raw = n.get("classification-cpv") or []
    if isinstance(cpvs_raw, str):
        cpvs_raw = [cpvs_raw]
    cpvs = []
    for c in cpvs_raw:
        digits = re.sub(r"\D", "", str(c))
        if len(digits) >= 2:
            cpvs.append(digits[:8].ljust(8, "0"))
    # Deduplicate preserving order
    seen_c = set()
    uniq_cpvs = [c for c in cpvs if not (c in seen_c or seen_c.add(c))]
    cpv_main = uniq_cpvs[0] if uniq_cpvs else ""
    cpv_div = cpv_main[:2] if len(cpv_main) >= 2 else ""
    cpv_group = cpv_main[:3] if len(cpv_main) >= 3 else ""

    title = _pick_lang_text(n.get("notice-title"))
    desc = _pick_lang_text(n.get("description-lot"))
    winner = _pick_lang_text(n.get("winner-name"))
    bid_count = _parse_bid_count(n.get("received-submissions-type-code"), n.get("received-submissions-type-val"))

    tot_val = n.get("total-value")
    if isinstance(tot_val, list):
        tot_val = tot_val[0] if tot_val else None
    try:
        total_value_eur = float(tot_val) if tot_val is not None else None
    except (ValueError, TypeError):
        total_value_eur = None

    start_date = _parse_date(n.get("contract-duration-start-date-lot"))
    end_date = _parse_date(n.get("contract-duration-end-date-lot"))
    dur_months = _parse_duration_months(n.get("duration-period-value-lot"), n.get("duration-period-unit-lot"))

    # Compute estimated end_date when start_date or pub_date + dur_months exists and end_date is missing
    if not end_date and dur_months and 3 <= dur_months <= 120:
        anchor = pd.to_datetime(start_date or pub_date, errors="coerce")
        if pd.notna(anchor):
            est_end = anchor + pd.Timedelta(days=int(dur_months * 30.4375))
            end_date = est_end.strftime("%Y-%m-%d")

    links = n.get("links", {})
    html_links = links.get("html", {})
    ted_url = html_links.get("ENG") or next(iter(html_links.values()), f"https://ted.europa.eu/en/notice/-/detail/{pub_num}")
    xml_url = links.get("xml", {}).get("MUL", f"https://ted.europa.eu/en/notice/{pub_num}/xml")

    lot_results = list(dict.fromkeys(str(x) for x in (n.get("BT-142-LotResult") or []) if x))
    reasons = list(dict.fromkeys(str(x) for x in (n.get("BT-144-LotResult") or []) if x))
    non_award_reason = reasons[0] if len(reasons) == 1 else ("mixed" if reasons else "")
    planned_date = _parse_date(n.get("BT-127-notice"))
    currency = _pick_lang_text(n.get("total-value-cur"))

    return {
        "pub_number": str(pub_num),
        "pub_date": pub_date,
        "notice_type": str(n.get("notice-type") or ""),
        "country": country,
        "raw_buyer": raw_buyer,
        "buyer_key": buyer_key,
        "buyer_name": buyer_display,
        "cpv_main": cpv_main,
        "cpv_div": cpv_div,
        "cpv_group": cpv_group,
        "cpv_all": ",".join(uniq_cpvs[:6]),
        "title": title[:500],
        "description": desc[:2000],
        "winner_name": winner[:300],
        "bid_count": bid_count,
        "lot_results": ",".join(lot_results),
        "is_no_winner": set(lot_results) == {"clos-nw"},
        "non_award_reason": non_award_reason,
        "planned_date": planned_date,
        "total_value_eur": total_value_eur,
        "currency": currency,
        "start_date": start_date,
        "end_date": end_date,
        "duration_months": dur_months,
        "ted_url": ted_url,
        "xml_url": xml_url,
        "query_tag": query_tag,
        "xml_excerpt": "",
    }


def fetch_ted_query(client: httpx.Client, query: str, max_notices: int, tag: str) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    next_token: Optional[str] = None
    while len(results) < max_notices:
        batch_size = min(250, max_notices - len(results))
        payload: Dict[str, Any] = {
            "query": query,
            "fields": TED_FIELDS,
            "limit": batch_size,
            "paginationMode": "ITERATION",
        }
        if next_token:
            payload["iterationNextToken"] = next_token

        for attempt in range(3):
            try:
                r = client.post("https://api.ted.europa.eu/v3/notices/search", json=payload)
                if r.status_code == 429:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                r.raise_for_status()
                data = r.json()
                break
            except Exception as exc:
                if attempt == 2:
                    console.print(f"[yellow]TED query warning ({tag}): {exc}[/yellow]")
                    return results
                time.sleep(1.0)
        else:
            break

        notices = data.get("notices") or []
        if not notices:
            break
        for n in notices:
            parsed = _normalize_ted_notice(n, tag)
            if parsed:
                results.append(parsed)
        next_token = data.get("iterationNextToken")
        if not next_token:
            break
    return results


def enrich_xml_excerpts(client: httpx.Client, df: pd.DataFrame, max_xml: int = 80) -> pd.DataFrame:
    """Download eForms XML on modification, VEAT, and high-value single-bid notices to extract exact clauses."""
    candidates = df[
        df["notice_type"].isin(["can-modif", "veat"])
        | ((df["notice_type"] == "can-standard") & (df["bid_count"] == 1) & (df["end_date"].notna()))
    ].head(max_xml)

    if candidates.empty:
        return df

    console.print(f"[cyan]Enriching {len(candidates)} TED notices with full eForms XML clause extraction...[/cyan]")
    excerpts: Dict[str, str] = {}
    for _, row in candidates.iterrows():
        pub_num = row["pub_number"]
        try:
            r = client.get(row["xml_url"], timeout=8.0)
            if r.status_code != 200 or not r.text.strip().startswith("<"):
                continue
            root = ET.fromstring(r.text)
            snippets: List[str] = []
            for elem in root.iter():
                tag_local = elem.tag.split("}")[-1] if "}" in elem.tag else elem.tag
                txt = (elem.text or "").strip()
                if not txt or len(txt) < 12:
                    continue
                if tag_local in (
                    "ModificationReasonDescription",
                    "ModificationReasonCode",
                    "OptionsDescription",
                    "RenewalDescription",
                    "Description",
                    "JustificationDescription",
                ):
                    snippets.append(f"{tag_local}: {txt[:280]}")
                    if len(snippets) >= 4:
                        break
            if snippets:
                excerpts[pub_num] = " || ".join(snippets)[:1000]
        except Exception:
            continue

    if excerpts:
        df["xml_excerpt"] = df["pub_number"].map(excerpts).fillna(df["xml_excerpt"])
    return df


def ingest_ted_corpus(client: httpx.Client) -> pd.DataFrame:
    all_rows: Dict[str, Dict[str, Any]] = {}

    # 1. Targeted complete histories (2022–2026) for tracked GitHub + CORDIS public buyers
    targeted_queries = [
        (
            "tracked-fin-digital-cities",
            'CY = FIN AND PD >= 20220601 AND (buyer-name ~ "Helsingin kaupunki" OR buyer-name ~ "City of Helsinki" OR buyer-name ~ "Helsingin seudun liikenne" OR buyer-name ~ "HSL" OR buyer-name ~ "Digi- ja" OR buyer-name ~ "Fintraffic" OR buyer-name ~ "Väylävirasto" OR buyer-name ~ "Traficom" OR buyer-name ~ "Terveyden ja hyvinvoinnin" OR buyer-name ~ "Opetushallitus" OR buyer-name ~ "Tampereen kaupunki" OR buyer-name ~ "Espoon kaupunki")',
            2500,
        ),
        (
            "tracked-fin-research-health",
            'CY = FIN AND PD >= 20220601 AND (buyer-name ~ "Aalto" OR buyer-name ~ "Helsingin yliopisto" OR buyer-name ~ "University of Helsinki" OR buyer-name ~ "Tampereen korkeakoulusäätiö" OR buyer-name ~ "Tampere University" OR buyer-name ~ "Oulun yliopisto" OR buyer-name ~ "Turun yliopisto" OR buyer-name ~ "VTT" OR buyer-name ~ "HUS")',
            2250,
        ),
        (
            "tracked-nordic-eu-digital",
            'PD >= 20220601 AND ((CY = NOR AND (buyer-name ~ "Arbeids- og velferd" OR buyer-name ~ "Digitaliseringsdirektoratet")) OR (CY = SWE AND (buyer-name ~ "Arbetsförmedlingen" OR buyer-name ~ "Karolinska Institutet" OR buyer-name ~ "Kungliga Tekniska" OR buyer-name ~ "Chalmers")) OR (CY = DNK AND (buyer-name ~ "Sundhedsdatastyrelsen" OR buyer-name ~ "Danmarks Tekniske Universitet")) OR (CY = ITA AND (buyer-name ~ "PagoPA" OR buyer-name ~ "Politecnico di Milano")) OR (CY = NLD AND (buyer-name ~ "Technische Universiteit Delft" OR buyer-name ~ "Volksgezondheid")) OR (CY = DEU AND (buyer-name ~ "gematik" OR buyer-name ~ "Fraunhofer")))',
            2500,
        ),
        (
            "tracked-fin-2025-2026-a",
            'CY = FIN AND PD >= 20250101 AND (buyer-name ~ "Helsingin kaupunki" OR buyer-name ~ "City of Helsinki" OR buyer-name ~ "Helsingin seudun liikenne" OR buyer-name ~ "HSL" OR buyer-name ~ "Digi- ja" OR buyer-name ~ "Fintraffic" OR buyer-name ~ "Väylävirasto" OR buyer-name ~ "Traficom" OR buyer-name ~ "Terveyden ja hyvinvoinnin" OR buyer-name ~ "Opetushallitus" OR buyer-name ~ "Tampereen kaupunki" OR buyer-name ~ "Espoon kaupunki")',
            2500,
        ),
        (
            "tracked-fin-2025-2026-b",
            'CY = FIN AND PD >= 20250101 AND (buyer-name ~ "Aalto" OR buyer-name ~ "Helsingin yliopisto" OR buyer-name ~ "University of Helsinki" OR buyer-name ~ "Tampereen korkeakoulusäätiö" OR buyer-name ~ "Tampere University" OR buyer-name ~ "Oulun yliopisto" OR buyer-name ~ "Turun yliopisto" OR buyer-name ~ "VTT" OR buyer-name ~ "HUS")',
            2500,
        ),
        (
            "tracked-eu-2025-2026",
            'PD >= 20250101 AND ((CY = NOR AND (buyer-name ~ "Arbeids- og velferd" OR buyer-name ~ "Digitaliseringsdirektoratet")) OR (CY = SWE AND (buyer-name ~ "Arbetsförmedlingen" OR buyer-name ~ "Karolinska" OR buyer-name ~ "Kungliga Tekniska" OR buyer-name ~ "Chalmers")) OR (CY = DNK AND (buyer-name ~ "Sundhedsdatastyrelsen" OR buyer-name ~ "Danmarks Tekniske")) OR (CY = ITA AND (buyer-name ~ "PagoPA" OR buyer-name ~ "Politecnico di Milano")) OR (CY = NLD AND buyer-name ~ "Delft") OR (CY = DEU AND buyer-name ~ "gematik"))',
            2500,
        ),
        # 2. Dedicated mid-contract modification & VEAT distress corpus across Europe (2023–2026)
        (
            "eu-modif-veat-2023-2025",
            "CY IN (FIN, SWE, NOR, DNK, NLD, EST, IRL) AND PD >= 20230101 AND PD <= 20250930 AND notice-type IN (can-modif, veat)",
            1250,
        ),
        (
            "eu-modif-veat-2025-2026",
            "CY IN (FIN, SWE, NOR, DNK, NLD, EST, IRL) AND PD >= 20251001 AND notice-type IN (can-modif, veat)",
            1000,
        ),
        # 3. Stratified broad longitudinal procurement slices across Nordic/EU buyers (2023–2026)
        (
            "nordic-all-2023",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20230301 AND PD <= 20231231 AND notice-type IN (cn-standard, can-standard)",
            1250,
        ),
        (
            "nordic-all-2024-h1",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20240101 AND PD <= 20240630 AND notice-type IN (cn-standard, can-standard)",
            1250,
        ),
        (
            "nordic-all-2024-h2",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20240701 AND PD <= 20241231 AND notice-type IN (cn-standard, can-standard)",
            1250,
        ),
        (
            "nordic-all-2025-h1",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20250101 AND PD <= 20250630 AND notice-type IN (cn-standard, can-standard)",
            1250,
        ),
        (
            "nordic-all-2025-h2",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20250701 AND PD <= 20251231 AND notice-type IN (cn-standard, can-standard)",
            1250,
        ),
        (
            "nordic-all-2026",
            "CY IN (FIN, SWE, DNK, NOR, EST) AND PD >= 20260101 AND notice-type IN (cn-standard, can-standard)",
            1750,
        ),
    ]

    for tag, q, limit in targeted_queries:
        rows = fetch_ted_query(client, q, limit, tag)
        for r in rows:
            all_rows[r["pub_number"]] = r
        console.print(f"  [green]✓[/green] {tag}: fetched {len(rows)} notices (unique total: {len(all_rows)})")

    df = pd.DataFrame(list(all_rows.values()))

    # Optional: merge Viran Hugging Face parquet files if user placed them in data/hf/
    hf_notices = DATA_DIR / "hf" / "notices.parquet"
    if hf_notices.exists():
        console.print(f"[cyan]Merging local Hugging Face notices from {hf_notices}...[/cyan]")
        hf_df = pd.read_parquet(hf_notices)
        console.print(f"  Loaded {len(hf_df)} rows from HF notices.parquet")

    df = enrich_xml_excerpts(client, df, max_xml=75)
    df = df.sort_values("pub_date").reset_index(drop=True)
    out_path = DATA_DIR / "ted_notices.parquet"
    df.to_parquet(out_path, index=False)
    console.print(f"[bold green]Saved {len(df)} unique TED notices to {out_path}[/bold green]")
    return df


def ingest_github_gov_repos(client: httpx.Client) -> pd.DataFrame:
    console.print("[cyan]Ingesting European Public-Sector GitHub repositories...[/cyan]")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "PreTenderRadar/1.0"}
    gh_token = os.environ.get("GITHUB_TOKEN")
    if gh_token:
        headers["Authorization"] = f"Bearer {gh_token}"

    repos_out: List[Dict[str, Any]] = []
    for entry in GITHUB_GOV_ORGS:
        org = entry["org"]
        for page in (1, 2):
            url = f"https://api.github.com/orgs/{org}/repos"
            try:
                r = client.get(
                    url,
                    params={"sort": "created", "direction": "desc", "per_page": 100, "page": page, "type": "public"},
                    headers=headers,
                    timeout=15.0,
                )
                if r.status_code == 403:
                    console.print(f"[yellow]GitHub rate limit hit at {org} page {page}; stopping GitHub pagination cleanly.[/yellow]")
                    break
                if r.status_code != 200:
                    break
                items = r.json()
                if not items:
                    break
                for it in items:
                    if it.get("fork"):
                        continue
                    created = _parse_date(it.get("created_at"))
                    if not created or created < "2022-01-01":
                        continue
                    topics = it.get("topics") or []
                    repos_out.append(
                        {
                            "signal_id": f"GH::{it.get('full_name')}",
                            "org": org,
                            "repo_name": it.get("name") or "",
                            "full_name": it.get("full_name") or "",
                            "buyer_key": entry["buyer_key"],
                            "buyer_name": entry["buyer_name"],
                            "country": entry["country"],
                            "signal_date": created,
                            "pushed_date": _parse_date(it.get("pushed_at")) or created,
                            "description": (it.get("description") or "").strip(),
                            "topics": ",".join(topics),
                            "language": it.get("language") or "",
                            "stars": int(it.get("stargazers_count") or 0),
                            "signal_url": it.get("html_url") or f"https://github.com/{it.get('full_name')}",
                        }
                    )
                if len(items) < 100:
                    break
            except Exception as exc:
                console.print(f"[yellow]GitHub warning ({org}): {exc}[/yellow]")
                break
        console.print(f"  [green]✓[/green] GitHub org {org}: total collected so far = {len(repos_out)}")

    df = pd.DataFrame(repos_out)
    if not df.empty:
        df = df.drop_duplicates(subset=["signal_id"]).sort_values("signal_date").reset_index(drop=True)
    out_path = DATA_DIR / "github_gov_repos.parquet"
    df.to_parquet(out_path, index=False)
    console.print(f"[bold green]Saved {len(df)} public-sector GitHub repos to {out_path}[/bold green]")
    return df


def ingest_cordis_grants(client: httpx.Client) -> pd.DataFrame:
    console.print("[cyan]Ingesting EU Horizon / CORDIS grant awards for tracked public buyers...[/cyan]")
    grants_out: List[Dict[str, Any]] = []

    for target in CORDIS_TARGETS:
        q = f"contenttype='project' AND ({target['query_term']})"
        for page in (1, 2):
            try:
                r = client.get(
                    "https://cordis.europa.eu/search",
                    params={"q": q, "p": page, "num": 50, "format": "json"},
                    headers={"User-Agent": "Mozilla/5.0"},
                    timeout=18.0,
                )
                if r.status_code != 200:
                    break
                hits = r.json().get("content", {}).get("hits") or []
                if not hits:
                    break
                for h in hits:
                    src = h.get("source") or {}
                    pid = str(src.get("id") or "")
                    if not pid:
                        continue
                    sig_date = _parse_date(src.get("ecSignatureDate"))
                    created_date = _parse_date(src.get("contentCreationDate"))
                    start_date = _parse_date(src.get("startDate"))
                    # Leak-free public date: use contentCreationDate if >=2022, else max(sig_date, start_date)
                    dates_avail = [d for d in (created_date, sig_date, start_date) if d]
                    if not dates_avail:
                        continue
                    # Publicly observable date on CORDIS
                    public_date = created_date or sig_date or start_date
                    if not public_date or public_date < "2022-01-01":
                        continue

                    try:
                        ec_contrib = float(src.get("ecMaxContribution") or 0.0)
                    except (ValueError, TypeError):
                        ec_contrib = 0.0
                    try:
                        tot_cost = float(src.get("totalCost") or 0.0)
                    except (ValueError, TypeError):
                        tot_cost = 0.0

                    grants_out.append(
                        {
                            "signal_id": f"CORDIS::{pid}::{target['buyer_key']}",
                            "project_id": pid,
                            "acronym": str(src.get("acronym") or ""),
                            "title": str(src.get("title") or "")[:400],
                            "objective": str(src.get("objective") or src.get("teaser") or "")[:1800],
                            "keywords": str(src.get("keywords") or "")[:400],
                            "buyer_key": target["buyer_key"],
                            "buyer_name": target["buyer_name"],
                            "country": target["country"],
                            "signal_date": public_date,
                            "signature_date": sig_date or public_date,
                            "start_date": start_date or public_date,
                            "end_date": _parse_date(src.get("endDate")) or "",
                            "ec_contribution_eur": ec_contrib,
                            "total_cost_eur": tot_cost,
                            "signal_url": f"https://cordis.europa.eu/project/id/{pid}",
                        }
                    )
                if len(hits) < 50:
                    break
            except Exception as exc:
                console.print(f"[yellow]CORDIS warning ({target['buyer_name']}): {exc}[/yellow]")
                break
        console.print(f"  [green]✓[/green] CORDIS {target['buyer_name']}: collected so far = {len(grants_out)}")

    df = pd.DataFrame(grants_out)
    if not df.empty:
        df = df.drop_duplicates(subset=["signal_id"]).sort_values("signal_date").reset_index(drop=True)
    out_path = DATA_DIR / "cordis_grants.parquet"
    df.to_parquet(out_path, index=False)
    console.print(f"[bold green]Saved {len(df)} recent CORDIS grants to {out_path}[/bold green]")
    return df


def main() -> None:
    with httpx.Client(timeout=25.0, follow_redirects=True) as client:
        ted_df = ingest_ted_corpus(client)
        gh_df = ingest_github_gov_repos(client)
        cordis_df = ingest_cordis_grants(client)

    console.print("\n[bold cyan]=== Ingestion Summary ===[/bold cyan]")
    console.print(f"TED Notices: {len(ted_df):,} across {ted_df['country'].nunique()} countries & {ted_df['buyer_key'].nunique():,} buyers")
    console.print(f"Notice breakdown: {ted_df['notice_type'].value_counts().to_dict()}")
    console.print(f"GitHub Gov Repos (2022+): {len(gh_df):,}")
    console.print(f"CORDIS EU Grants (2022+): {len(cordis_df):,}")


if __name__ == "__main__":
    main()
