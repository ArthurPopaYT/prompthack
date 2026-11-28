"""Interpretable multilingual concept & technical token matcher (zero black box).

Maps domain terms across English, Finnish, Swedish, Norwegian, Danish, Dutch, German, and Italian
into explicit canonical domain tags + extracts shared specific technical identifiers so every
(Signal X -> Tender Y) link shows the exact human-readable reason it matched.
"""
from __future__ import annotations

import functools
import re
from typing import Dict, List, Set, Tuple

# Multilingual concept lexicon -> canonical concept tag + target CPV 2-digit divisions
CONCEPT_LEXICON: Dict[str, Tuple[List[str], List[str]]] = {
    "cloud-platform-devops": (
        ["kubernetes", "openshift", "platta", "docker", "container", "pilvipalvelu",
         "azure", "aws", "bigquery", "devops", "ci/cd", "terraform", "käyttöpalvelu",
         "moln", "systemarkitekt", "systemförvalt", "it-arkitekt", "arkitektur", "alusta", "tietojärjestelmä"],
        ["72", "48"],
    ),
    "identity-auth-security": (
        ["iam", "keycloak", "oauth", "oidc", "tunnistautuminen", "suomi.fi", "autentisering", "bankid",
         "eidas", "digital wallet", "lompakko", "cybersecurity", "tietoturva", "siem", "nis2", "pentest",
         "varmenteet", "informationssäkerhet", "cybersäkerhet", "kyberturva"],
        ["72", "48"],
    ),
    "health-ehr-fhir": (
        ["fhir", "hl7", "ehr", "potilastietojärjestelmä", "kanta-palvelu", "terveydenhuolto", "clinical",
         "klinisk", "sjukvård", "sundhed", "e-rezept", "telematik", "diagnostiikka", "apotek", "medical",
         "journalsystem", "medicinsk", "vård", "terveys", "sosiaali", "hyvinvointi"],
        ["33", "72", "48", "85"],
    ),
    "mobility-transit-ticketing": (
        ["joukkoliikenne", "reittiopas", "digitransit", "gtfs", "ticketing", "lippu", "matkakortti",
         "pysäköinti", "parking", "raideliikenne", "raitiovaunu", "telematiikka", "jore",
         "kollektivtrafik", "järnväg", "liikenne", "väylä", "tieliikenne", "fintraffic"],
        ["34", "48", "72", "60", "32", "50", "45", "71"],
    ),
    "geospatial-gis-urban": (
        ["gis", "paikkatieto", "3d-kaupunkimalli", "citygml", "geoserver", "postgis", "lidar",
         "kaukokartoitus", "kaavoitus", "tilastoruudukko"],
        ["71", "72", "38", "48"],
    ),
    "data-ai-analytics": (
        ["data-alusta", "datalake", "snowflake", "databricks", "analytics", "tiedolla johtaminen", "tekoäly",
         "machine learning", "raportointijärjestelmä", "avoin data", "opendata", "tilasto", "api-hallinta"],
        ["72", "48"],
    ),
    "education-library-digital": (
        ["opintopolku", "oppimisympäristö", "moodle", "kansalliskirjasto", "finna", "doria",
         "digitointi", "tutkimustietovaranto", "opetus", "koulutus", "koski"],
        ["72", "48", "80", "22"],
    ),
    "employment-welfare-case": (
        ["työllisyys", "jobtech", "arbetsmarknad", "työnhaku", "etuus", "käsittelyjärjestelmä",
         "velferd", "soknad", "case management", "asianhallinta", "päätöksenteko", "palvelutarjotin"],
        ["72", "48", "79"],
    ),
    "payments-einvoicing": (
        ["pagopa", "verkkomaksu", "verkkolasku", "peppol", "taloushallinto",
         "erp", "sap", "billing", "laskutus", "pagamenti"],
        ["72", "48", "66", "79"],
    ),
    "quantum-cryo-nanofab": (
        ["quantum", "kvantti", "qubit", "cryostat", "cryogenic", "dilution refrigerator", "kryostaatti", "cleanroom",
         "puhdastila", "lithography", "litografia", "nanofabrication", "superconducting", "suprajohte"],
        ["38", "31", "42", "73"],
    ),
    "photonics-optics-laser": (
        ["laser", "photonics", "fotoniikka", "optical", "optinen", "spectrometer", "spektrometri",
         "microscope", "mikroskooppi", "hyperspectral", "detector", "x-ray", "angiography"],
        ["38", "33"],
    ),
    "biomed-imaging-lab": (
        ["mri", "magnetoencephalography", "sequencing", "sekvensointi", "mass spectrometry",
         "massaspektrometri", "chromatography", "flow cytometry", "biobank", "proteomics",
         "genomics", "reagent", "reagenssi", "immunological", "hematolog", "multiplexing", "diagnostics"],
        ["38", "33", "24"],
    ),
    "hpc-compute-clusters": (
        ["high-performance computing", "hpc", "gpu", "supercomputer", "laskentaklusteri",
         "tallennusjärjestelmä", "konesali", "datacenter"],
        ["30", "48", "72", "32"],
    ),
    "energy-hydrogen-battery": (
        ["hydrogen", "vety", "battery", "electrolyser", "electrochemical", "fuel cell", "polttokenno",
         "photovoltaic", "smart grid", "sähköverkko", "charging", "heat pump", "lämpöpumppu"],
        ["09", "31", "38", "42", "45"],
    ),
    "autonomous-robotics-drones": (
        ["unmanned", "drone", "uav", "robotics", "robotti", "radar", "tutka",
         "gnss", "satellite", "satelliitti", "6g", "5g", "wireless", "antenna", "testbed"],
        ["38", "32", "34", "35", "48"],
    ),
    "construction-campus-renovation": (
        ["peruskorjaus", "renovation", "laboratory building", "talotekniikka", "hvac", "arkkitehti",
         "modular building", "moodulhoone", "byggprojektledare", "anläggning", "infrastruktur", "väg", "bro"],
        ["45", "71", "39", "38", "32", "44"],
    ),
}

STOPWORDS: Set[str] = {
    "the", "and", "for", "with", "from", "that", "this", "into", "project", "system", "service",
    "services", "public", "open", "new", "data", "app", "web", "api", "core", "common", "shared",
    "test", "demo", "template", "docs", "config", "infra", "client", "frontend", "backend",
    "hankinta", "palvelu", "palvelut", "järjestelmä", "järjestelmän", "kaupunki", "kaupungin",
    "helsinki", "helsingin", "suomi", "finland", "sweden", "sverige", "norway", "norge", "denmark",
    "danmark", "italia", "nederland", "yliopisto", "university", "korkeakoulu", "sopimus",
    "puitejärjestelmä", "tarjouspyyntö", "osallistumispyyntö", "option", "optio", "vuosi", "vuotta",
    "och", "att", "för", "med", "som", "till", "inom", "avtal", "upphandling", "tjenester", "anskaffelse",
    "high", "procure", "procurement", "contract", "award", "notice", "framework", "agreement",
}


# Pre-compile concept regex patterns once at import time for 50x speedup
COMPILED_CONCEPTS: Dict[str, Tuple[List[Tuple[str, re.Pattern[str]]], List[str]]] = {
    cname: (
        [
            (t, re.compile(rf"\b{re.escape(t)}\b" if len(t) <= 5 else rf"\b{re.escape(t)}"))
            for t in terms
        ],
        divs,
    )
    for cname, (terms, divs) in CONCEPT_LEXICON.items()
}


@functools.lru_cache(maxsize=65536)
def extract_concepts_and_cpvs(text: str) -> Tuple[Set[str], Set[str], Dict[str, List[str]]]:
    """Return (matched_concepts, expected_cpv_divs, {concept: [matched_terms]})."""
    low = (text or "").lower()
    concepts: Set[str] = set()
    expected_divs: Set[str] = set()
    evidence: Dict[str, List[str]] = {}
    for cname, (compiled_terms, divs) in COMPILED_CONCEPTS.items():
        hits = [t for t, pat in compiled_terms if pat.search(low)]
        if hits:
            concepts.add(cname)
            expected_divs.update(divs)
            evidence[cname] = sorted(set(hits))[:4]
    return concepts, expected_divs, evidence


@functools.lru_cache(maxsize=65536)
def extract_specific_tokens(text: str) -> Set[str]:
    """Extract informative domain tokens (>=4 chars, non-stopword) for direct lexical overlap."""
    low = (text or "").lower()
    low = re.sub(r"[-_/.,:;()\[\]]+", " ", low)
    words = re.findall(r"[a-zäöåæøü0-9]{4,}", low)
    return {w for w in words if w not in STOPWORDS and not w.isdigit()}


def explain_alignment(
    sig_text: str,
    tender_text: str,
    tender_cpv_div: str,
) -> Tuple[float, List[str]]:
    """Compute an interpretable alignment score and human-readable match reasons."""
    sig_concepts, sig_expected_divs, sig_ev = extract_concepts_and_cpvs(sig_text)
    ten_concepts, _, ten_ev = extract_concepts_and_cpvs(tender_text)

    shared_concepts = sorted(sig_concepts & ten_concepts)
    sig_toks = extract_specific_tokens(sig_text)
    ten_toks = extract_specific_tokens(tender_text)
    shared_toks = sorted(sig_toks & ten_toks)

    score = 0.0
    reasons: List[str] = []

    if tender_cpv_div and tender_cpv_div in sig_expected_divs:
        score += 1.5
        reasons.append(f"CPV {tender_cpv_div} matches predicted procurement category")

    if shared_concepts:
        score += 2.2 * len(shared_concepts)
        for c in shared_concepts[:2]:
            s_terms = ", ".join(sig_ev.get(c, [])[:2])
            t_terms = ", ".join(ten_ev.get(c, [])[:2])
            reasons.append(f"Shared domain '{c}' (signal: [{s_terms}] -> tender: [{t_terms}])")

    if shared_toks:
        score += 1.3 * min(4, len(shared_toks))
        reasons.append(f"Direct term overlap: {', '.join(shared_toks[:5])}")

    return round(score, 2), reasons
