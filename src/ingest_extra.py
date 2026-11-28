"""Ingest additional creative public-sector signal streams + top up Swedish TED buyers:
1. Top-up TED notices (2023-2026) for Swedish public employers + re-canonicalize buyer_key across ted_notices.parquet
2. JobTech Public-Sector Job Postings (historical.api.jobtechdev.se + jobsearch.api.jobtechdev.se) -> PB-06
3. Finnish Government / Ministry Project Registry (api.hankeikkuna.fi) -> PB-07
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict, List

import httpx
import pandas as pd
from rich.console import Console

from src.entities import (
    HANKEIKKUNA_PREFIX_MAP,
    JOBTECH_PUBLIC_EMPLOYERS,
    canonicalize_buyer,
)
from src.ingest import DATA_DIR, fetch_ted_query

console = Console()


def topup_swedish_ted_and_recanonicalize(client: httpx.Client) -> pd.DataFrame:
    ted_path = DATA_DIR / "ted_notices.parquet"
    df = pd.read_parquet(ted_path)

    queries = [
        (
            "swe-jobtech-buyers-2023-2026-a",
            'CY = SWE AND PD >= 20230101 AND (buyer-name ~ "Region Stockholm" OR buyer-name ~ "Stockholms läns landsting" OR buyer-name ~ "Trafikverket" OR buyer-name ~ "Lunds universitet")',
            1750,
        ),
        (
            "swe-jobtech-buyers-2023-2026-b",
            'CY = SWE AND PD >= 20230101 AND (buyer-name ~ "Uppsala universitet" OR buyer-name ~ "Göteborgs Stad" OR buyer-name ~ "Göteborgs stad")',
            1500,
        ),
    ]
    new_rows: List[Dict[str, Any]] = []
    for tag, q, lim in queries:
        rows = fetch_ted_query(client, q, lim, tag)
        console.print(f"  [green]✓[/green] {tag}: fetched {len(rows)} TED notices")
        new_rows.extend(rows)

    if new_rows:
        df = (
            pd.concat([df, pd.DataFrame(new_rows)], ignore_index=True)
            .drop_duplicates(subset=["pub_number"])
            .reset_index(drop=True)
        )

    # Re-canonicalize buyer_key & buyer_name across the entire table using updated BUYER_ALIAS_PATTERNS
    keys, names = [], []
    for rb, ctry in zip(df["raw_buyer"], df["country"]):
        k, n = canonicalize_buyer(str(rb or ""), str(ctry or ""))
        keys.append(k)
        names.append(n)
    df["buyer_key"] = keys
    df["buyer_name"] = names
    df = df.sort_values("pub_date").reset_index(drop=True)
    df.to_parquet(ted_path, index=False)
    console.print(f"[bold green]TED corpus updated & re-canonicalized: {len(df):,} unique notices[/bold green]")
    return df


def ingest_jobtech_public_jobs(client: httpx.Client) -> pd.DataFrame:
    console.print("[cyan]Ingesting Swedish public-sector technical & project-lead job postings (JobTech API)...[/cyan]")
    rows_out: List[Dict[str, Any]] = []

    role_keywords = ["projektledare", "systemarkitekt", "it", "upphandlare", "forskningsingenjör", "infrastruktur"]

    for emp in JOBTECH_PUBLIC_EMPLOYERS:
        match_sub = emp["match_sub"]

        # 1. Historical jobs (2023-2026) — JobTech historical API uses simple space-separated q + historical-from/to
        for kw in role_keywords:
            q = f'"{emp["query"]}" {kw}'
            try:
                r = client.get(
                    "https://historical.api.jobtechdev.se/search",
                    params={
                        "q": q,
                        "historical-from": "2023-01-01T00:00:00",
                        "historical-to": "2026-10-31T23:59:59",
                        "limit": 100,
                    },
                    headers={"Accept": "application/json"},
                    timeout=18.0,
                )
                if r.status_code != 200:
                    continue
                for h in r.json().get("hits") or []:
                    emp_obj = h.get("employer") or {}
                    emp_name = str(emp_obj.get("name") or "").strip()
                    if match_sub not in emp_name.lower():
                        continue
                    pub_date = str(h.get("publication_date") or "")[:10]
                    if not pub_date or pub_date < "2023-01-01":
                        continue
                    desc_obj = h.get("description") or {}
                    desc_txt = str(desc_obj.get("text") or "").strip()
                    jid = str(h.get("id") or "")
                    url = h.get("webpage_url") or f"https://arbetsformedlingen.se/platsbanken/annonser/{jid}"
                    rows_out.append(
                        {
                            "signal_id": f"JOB-HIST::{jid}",
                            "buyer_key": emp["buyer_key"],
                            "buyer_name": emp["buyer_name"],
                            "country": "SWE",
                            "signal_date": pub_date,
                            "headline": str(h.get("headline") or "")[:240],
                            "description": desc_txt[:1500],
                            "employer_raw": emp_name,
                            "signal_url": url,
                        }
                    )
            except Exception as exc:
                console.print(f"[yellow]JobTech hist warning ({emp['buyer_name']}): {exc}[/yellow]")

        # 2. Live open postings (2026)
        try:
            rl = client.get(
                "https://jobsearch.api.jobtechdev.se/search",
                params={"q": emp["query"], "limit": 100},
                headers={"Accept": "application/json"},
                timeout=15.0,
            )
            if rl.status_code == 200:
                for h in rl.json().get("hits") or []:
                    emp_obj = h.get("employer") or {}
                    emp_name = str(emp_obj.get("name") or "").strip()
                    if match_sub not in emp_name.lower():
                        continue
                    pub_date = str(h.get("publication_date") or "")[:10]
                    if not pub_date or pub_date < "2025-01-01":
                        continue
                    desc_obj = h.get("description") or {}
                    desc_txt = str(desc_obj.get("text") or "").strip()
                    jid = str(h.get("id") or "")
                    url = h.get("webpage_url") or f"https://arbetsformedlingen.se/platsbanken/annonser/{jid}"
                    rows_out.append(
                        {
                            "signal_id": f"JOB-LIVE::{jid}",
                            "buyer_key": emp["buyer_key"],
                            "buyer_name": emp["buyer_name"],
                            "country": "SWE",
                            "signal_date": pub_date,
                            "headline": str(h.get("headline") or "")[:240],
                            "description": desc_txt[:1500],
                            "employer_raw": emp_name,
                            "signal_url": url,
                        }
                    )
        except Exception as exc:
            console.print(f"[yellow]JobTech live warning ({emp['buyer_name']}): {exc}[/yellow]")

        time.sleep(0.1)
        console.print(f"  [green]✓[/green] JobTech {emp['buyer_name']}: collected so far = {len(rows_out)}")

    df = pd.DataFrame(rows_out)
    if not df.empty:
        # Deduplicate same buyer + headline + date across hist/live feeds
        df = (
            df.drop_duplicates(subset=["buyer_key", "headline", "signal_date"])
            .sort_values("signal_date")
            .reset_index(drop=True)
        )
    out_path = DATA_DIR / "jobtech_public_jobs.parquet"
    df.to_parquet(out_path, index=False)
    console.print(f"[bold green]Saved {len(df)} verified public-sector job signals to {out_path}[/bold green]")
    return df


def _pick_fi_text(obj: Any) -> str:
    if not obj:
        return ""
    if isinstance(obj, str):
        return obj.strip()
    if isinstance(obj, dict):
        return str(obj.get("fi") or obj.get("en") or obj.get("sv") or "").strip()
    return ""


def ingest_hankeikkuna_projects(client: httpx.Client) -> pd.DataFrame:
    console.print("[cyan]Ingesting Finnish Government Project Mandates (Hankeikkuna API)...[/cyan]")
    terms = [
        "tietojärjestelmä", "digitaalinen", "alusta", "tekoäly", "liikenne",
        "terveys", "opetus", "rekisteri", "hanke", "selvitys", "ohjelma", "palvelu",
    ]
    rows_out: Dict[str, Dict[str, Any]] = {}

    for term in terms:
        try:
            r = client.post(
                "https://api.hankeikkuna.fi/api/v2/kohteet/haku",
                json={"size": 200, "tekstihaku": term, "asettamispaivaAlku": "2022-06-01"},
                timeout=18.0,
            )
            if r.status_code != 200:
                continue
            for item in r.json().get("result") or []:
                kohde = item.get("kohde") or {}
                tunnus = str(kohde.get("tunnus") or "").strip()
                if not tunnus:
                    continue
                m = re.match(r"^([A-Z]+)", tunnus)
                if not m:
                    continue
                prefix = m.group(1)
                if prefix not in HANKEIKKUNA_PREFIX_MAP:
                    continue
                buyer_key, buyer_name = HANKEIKKUNA_PREFIX_MAP[prefix]

                sig_date = str(kohde.get("asettamisPaiva") or kohde.get("aloitusPaiva") or "")[:10]
                if not sig_date or sig_date < "2022-06-01":
                    continue

                title = _pick_fi_text(kohde.get("nimi"))
                summary = _pick_fi_text(kohde.get("tiivistelma")) or _pick_fi_text(kohde.get("kuvaus"))
                kw_list = [_pick_fi_text(kw) for kw in (item.get("asiasanat") or []) if _pick_fi_text(kw)]
                if not title:
                    continue

                rows_out[tunnus] = {
                    "signal_id": f"HANKE::{tunnus}",
                    "tunnus": tunnus,
                    "ministry_prefix": prefix,
                    "buyer_key": buyer_key,
                    "buyer_name": buyer_name,
                    "country": "FIN",
                    "signal_date": sig_date,
                    "title": title[:320],
                    "description": f"{summary} {' '.join(kw_list)}"[:1600],
                    "keywords": ", ".join(kw_list[:8]),
                    "signal_url": f"https://valtioneuvosto.fi/hanke?tunnus={tunnus}",
                }
        except Exception as exc:
            console.print(f"[yellow]Hankeikkuna warning ({term}): {exc}[/yellow]")

    df = pd.DataFrame(list(rows_out.values()))
    if not df.empty:
        df = df.sort_values("signal_date").reset_index(drop=True)
    out_path = DATA_DIR / "hankeikkuna_projects.parquet"
    df.to_parquet(out_path, index=False)
    console.print(f"[bold green]Saved {len(df)} mapped Finnish ministry mandates to {out_path}[/bold green]")
    return df


def main() -> None:
    with httpx.Client(timeout=25.0, follow_redirects=True, headers={"User-Agent": "PreTenderRadar/1.0"}) as client:
        topup_swedish_ted_and_recanonicalize(client)
        ingest_jobtech_public_jobs(client)
        ingest_hankeikkuna_projects(client)


if __name__ == "__main__":
    main()
