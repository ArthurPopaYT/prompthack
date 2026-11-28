"""Organisation-level contact unit + failure reason for TED leads, parsed from the public eForms notice XML.

Privacy rule (agreed for the demo, and in line with Viran's dataset terms on officer contact details):
  * NEVER store a named contact person (eForms ``cac:Contact/cbc:Name``).
  * Keep an e-mail only if it looks like a shared/role mailbox (info@, registrator@, upphandling@ ...),
    never a personal ``first.last@`` address. Personal details stay behind the "Open TED notice" link.
  * Keep organisation-level data: buyer unit / department, buyer website, switchboard phone, city,
    and the review body (where complaints go).

Failure reasons use the official eForms code lists (OP-TED eForms SDK):
  winner-selection-status (BT-142) and non-award-justification (BT-144).
"""
from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

import httpx

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "outputs"
DETAILS_PATH = OUT_DIR / "notice_details.json"

NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "efac": "http://data.europa.eu/p27/eforms-ubl-extension-aggregate-components/1",
    "efbc": "http://data.europa.eu/p27/eforms-ubl-extension-basic-components/1",
}

# eForms SDK code list "winner-selection-status" (BT-142).
RESULT_STATUS = {
    "clos-nw": "Closed with no winner",
    "open-nw": "No winner yet, procedure still open",
    "selec-w": "Winner selected",
}

# eForms SDK code list "non-award-justification" (BT-144), English labels verbatim.
NON_AWARD_REASON = {
    "all-rej": "All tenders, requests to participate or projects were withdrawn or found inadmissible",
    "chan-need": "Decision of the buyer, because of a change in needs",
    "ins-fund": "Decision of the buyer, because of insufficient funds",
    "no-rece": "No tenders, requests to participate or projects were received",
    "no-signed": "The highest ranked tenderer(s) refused to sign the contract",
    "one-admis": "Only one admissible tender, request to participate or project was received",
    "other": "Other",
    # Code the eForms SDK uses when the buyer withheld the reason from publication.
    "unpublished": "Not published by the buyer",
    "rev-body": "Decision of a review body or another judicial body",
    "rev-buyer": "Decision of the buyer following a tenderer's request to review the award",
    "tch-pr-error": "Decision of the buyer, not following a tenderer's request to review the award, because of technical or procedural errors",
}

# What each reason means for a supplier preparing for the re-run (our wording, not TED's).
SUPPLIER_ANGLE = {
    "no-rece": "Nobody bid: the spec, deadline or qualification bar was likely too tight. Offer spec feedback in the next market consultation.",
    "all-rej": "Every bid was withdrawn or inadmissible: check the qualification and format requirements before the re-run.",
    "one-admis": "Only one valid bid, so the buyer had no competition: a second credible bidder is exactly what the re-run needs.",
    "chan-need": "The buyer's needs changed: expect a re-scoped call; track the buyer's planning documents.",
    "ins-fund": "Bids exceeded the budget: a re-run may come with a smaller scope or a bigger budget; price matters.",
    "no-signed": "The winner refused to sign: the need is unchanged, so a quick re-run is likely.",
    "rev-body": "A review body stopped the award: read the ruling for what must change in the re-run.",
    "rev-buyer": "A bidder's complaint led the buyer to withdraw: read the notice for what the buyer will fix.",
    "tch-pr-error": "The buyer cancelled over a procedural error: the need is unchanged, so a corrected re-run is likely.",
    "other": "The notice gives no standard reason: read the full notice text for the buyer's explanation.",
    "unpublished": "The buyer did not publish the reason: ask in the market dialogue what will change in the re-run.",
}

# Local parts that identify a shared / role mailbox rather than a person.
# Short generic words must be the whole first token (so "postma.jan@" is NOT a role mailbox);
# long Nordic procurement/registry stems may be followed by more letters ("inkopsavdelningen", "forvaltningsrattenigoteborg").
ROLE_MAILBOX = re.compile(
    r"^(?:(?:info|kontakt|contact|post|posti|mail|office|support|service|tender|tenders|procurement|kansli|vaxel)(?:$|[._\-\d])"
    r"|registrator|registry|registratur|kirjaamo|postmottak|postkasse|kundservice|upphandling|inkop|hankinta|hankinnat|"
    r"indkob|udbud|innkjop|anskaffelse|forvaltningsratten|strategisktinkop)",
    re.IGNORECASE,
)


def _txt(el: Optional[ET.Element], path: str) -> str:
    if el is None:
        return ""
    found = el.find(path, NS)
    return (found.text or "").strip() if found is not None and found.text else ""


def is_role_mailbox(email: str) -> bool:
    """True for shared mailboxes (registrator@, info@, upphandling.slso@ ...); False for personal first.last@ ones."""
    return bool(ROLE_MAILBOX.match(email.split("@", 1)[0].lower()))


def _org_public_view(org: ET.Element) -> Dict[str, Any]:
    """Organisation-level fields only. The contact person's name is checked for presence, never stored."""
    company = org.find("efac:Company", NS)
    email = _txt(company, "cac:Contact/cbc:ElectronicMail")
    return {
        "org_id": _txt(company, "cac:PartyIdentification/cbc:ID"),
        "name": _txt(company, "cac:PartyName/cbc:Name"),
        "department": _txt(company, "cac:PostalAddress/cbc:Department"),
        "city": _txt(company, "cac:PostalAddress/cbc:CityName"),
        "website": _txt(company, "cbc:WebsiteURI"),
        "switchboard": _txt(company, "cac:Contact/cbc:Telephone"),
        "shared_mailbox": email if email and is_role_mailbox(email) else "",
        "personal_contact_withheld": bool(_txt(company, "cac:Contact/cbc:Name")) or bool(email and not is_role_mailbox(email)),
    }


def parse_notice_xml(xml_text: str) -> Dict[str, Any]:
    """Extract result status, non-award reason, bid count, buyer unit and review body from one eForms notice."""
    root = ET.fromstring(xml_text)
    orgs: Dict[str, Dict[str, Any]] = {}
    for org in root.iter(f"{{{NS['efac']}}}Organization"):
        view = _org_public_view(org)
        if view["org_id"]:
            orgs[view["org_id"]] = view

    buyer_id = _txt(root, "cac:ContractingParty/cac:Party/cac:PartyIdentification/cbc:ID")
    review_id = _txt(root, ".//cac:AppealReceiverParty/cac:PartyIdentification/cbc:ID")

    lot_results = []
    for lr in root.iter(f"{{{NS['efac']}}}LotResult"):
        bids = None
        for st in lr.findall("efac:ReceivedSubmissionsStatistics", NS):
            if _txt(st, "efbc:StatisticsCode") == "tenders":
                try:
                    bids = int(float(_txt(st, "efbc:StatisticsNumeric")))
                except ValueError:
                    pass
        lot_results.append({
            "status": _txt(lr, "cbc:TenderResultCode"),
            "reason": _txt(lr, "efac:DecisionReason/efbc:DecisionReasonCode"),
            "bids": bids,
        })

    failed = [r for r in lot_results if r["status"] in ("clos-nw", "open-nw")]
    main = failed[0] if failed else (lot_results[0] if lot_results else {"status": "", "reason": "", "bids": None})
    reason = main["reason"]

    # Procedure facts used to pick the Art. 40 brief's dialogue questions (procedure-level, no personal data).
    proj = root.find("cac:ProcurementProject", NS)
    est = proj.find("cac:RequestedTenderTotal/cbc:EstimatedOverallContractAmount", NS) if proj is not None else None
    frameworks = [e.text for e in root.iter(f"{{{NS['cbc']}}}ContractingSystemTypeCode")
                  if e.get("listName") == "framework-agreement" and e.text]
    return {
        "procedure_type": _txt(root, "cac:TenderingProcess/cbc:ProcedureCode"),
        "contract_nature": _txt(proj, "cbc:ProcurementTypeCode"),
        "scope": _txt(proj, "cbc:Description")[:600],
        "cpv_main": _txt(proj, "cac:MainCommodityClassification/cbc:ItemClassificationCode"),
        "estimated_value": float(est.text) if est is not None and est.text else None,
        "estimated_currency": est.get("currencyID") if est is not None else None,
        "framework": bool(frameworks) and any(f != "none" for f in frameworks),
        "notice_type": _txt(root, "cbc:NoticeTypeCode"),
        "result_status": main["status"],
        "result_status_label": RESULT_STATUS.get(main["status"], ""),
        "non_award_reason": reason,
        "non_award_reason_label": NON_AWARD_REASON.get(reason, ""),
        "supplier_angle": SUPPLIER_ANGLE.get(reason, ""),
        "bids_received": main["bids"],
        "lots_total": len(lot_results),
        "lots_without_winner": len(failed),
        "field_sources": {
            "result_status": "TED eForms XML: efac:LotResult/cbc:TenderResultCode (BT-142)",
            "non_award_reason": "TED eForms XML: efac:LotResult/efac:DecisionReason/efbc:DecisionReasonCode (BT-144)",
            "bids_received": "TED eForms XML: efac:ReceivedSubmissionsStatistics/efbc:StatisticsNumeric where StatisticsCode=tenders",
            "procedure_type": "TED eForms XML: cac:TenderingProcess/cbc:ProcedureCode",
            "contract_nature": "TED eForms XML: cac:ProcurementProject/cbc:ProcurementTypeCode",
            "cpv_main": "TED eForms XML: cac:ProcurementProject/cac:MainCommodityClassification/cbc:ItemClassificationCode",
            "estimated_value": "TED eForms XML: cac:RequestedTenderTotal/cbc:EstimatedOverallContractAmount",
            "scope": "TED eForms XML: cac:ProcurementProject/cbc:Description",
            "buyer_unit": "TED eForms XML: cac:ContractingParty/cac:Party",
        },
        "buyer_unit": orgs.get(buyer_id, {}),
        "review_body": orgs.get(review_id, {}) if review_id and review_id != buyer_id else {},
    }


def pub_number_from_url(url: str) -> Optional[str]:
    m = re.search(r"ted\.europa\.eu/.*?(\d{3,8}-\d{4})", url or "")
    return m.group(1) if m else None


def fetch_notice_details(client: httpx.Client, pub_number: str, attempts: int = 5) -> Dict[str, Any]:
    url = f"https://ted.europa.eu/en/notice/{pub_number}/xml"
    for attempt in range(attempts):
        r = client.get(url)
        if r.status_code != 429:
            break
        # TED rate-limits bursts: honour Retry-After if given, else back off 2s, 4s, 8s ...
        retry_after = r.headers.get("Retry-After", "")
        time.sleep(float(retry_after) if retry_after.isdigit() else 2.0 * (2 ** attempt))
    r.raise_for_status()
    details = parse_notice_xml(r.content.decode("utf-8-sig", errors="replace"))
    details.update(
        pub_number=pub_number,
        ted_url=f"https://ted.europa.eu/en/notice/-/detail/{pub_number}",
        fetched_at=datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    )
    return details


def get_notice_details(pub_number: str, allow_fetch: bool = True) -> Optional[Dict[str, Any]]:
    """One notice from the cache; on a miss (and if allowed) fetch it live from TED and add it to the cache."""
    if not re.fullmatch(r"\d{3,8}-\d{4}", pub_number or ""):
        return None
    cached = load_details().get(pub_number)
    if cached and "procedure_type" in cached:
        return cached
    if not allow_fetch:
        return cached
    enrich_notices([pub_number], refresh=True, workers=1)
    return load_details().get(pub_number)


def load_details() -> Dict[str, Dict[str, Any]]:
    if not DETAILS_PATH.exists():
        return {}
    return json.loads(DETAILS_PATH.read_text(encoding="utf-8")).get("notices", {})


def enrich_notices(pub_numbers: Iterable[str], refresh: bool = False, workers: int = 2) -> Dict[str, Any]:
    """Fetch + parse each TED notice once; cache the organisation-level view in outputs/notice_details.json."""
    cache = load_details()
    todo = sorted({p for p in pub_numbers if p and (refresh or p not in cache)})
    errors: Dict[str, str] = {}

    def one(pub: str) -> None:
        try:
            with httpx.Client(timeout=20.0, follow_redirects=True, headers={"User-Agent": "SignalBefore/1.0"}) as c:
                cache[pub] = fetch_notice_details(c, pub)
        except Exception as exc:  # network / parse errors are reported, never fatal
            errors[pub] = str(exc)[:200]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, todo))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "source": "TED eForms notice XML (public). Organisation-level fields only; named contact persons are never stored.",
        "notices": dict(sorted(cache.items())),
    }
    DETAILS_PATH.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"fetched": len(todo) - len(errors), "cached_total": len(cache), "errors": errors}


def lead_pub_numbers(watchlist: List[Dict[str, Any]], extra: Iterable[str] = ()) -> List[str]:
    """TED publication numbers behind every TED-sourced lead, plus any extra refs (e.g. the scorecard story)."""
    pubs = [pub_number_from_url(w.get("signal_url", "")) for w in watchlist]
    return sorted({p for p in list(pubs) + list(extra) if p})

