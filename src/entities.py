"""Canonical buyer normalization, CPV taxonomy labels, and external source mappings."""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Tuple

# CPV 2-digit division names (plain, scannable labels)
CPV_DIVISIONS: Dict[str, str] = {
    "03": "Agricultural & forestry products",
    "09": "Energy, fuels & electricity",
    "14": "Mining & basic metals",
    "15": "Food & catering products",
    "18": "Clothing & protective gear",
    "22": "Printed matter & publishing",
    "24": "Chemical products & reagents",
    "30": "Office & computing hardware",
    "31": "Electrical machinery & apparatus",
    "32": "Radio, telecom & AV equipment",
    "33": "Medical, imaging & hospital devices",
    "34": "Transport equipment & vehicles",
    "35": "Security, fire & defense equipment",
    "37": "Musical, sports & craft goods",
    "38": "Laboratory, optical & precision instruments",
    "39": "Furniture & building furnishings",
    "42": "Industrial machinery",
    "43": "Mining & earthmoving machinery",
    "44": "Construction structures & materials",
    "45": "Construction & civil engineering work",
    "48": "Software packages & information systems",
    "50": "Repair & maintenance services",
    "51": "Installation services",
    "55": "Hotel, restaurant & canteen services",
    "60": "Transport services",
    "63": "Supporting transport & logistics",
    "64": "Postal & telecom services",
    "65": "Public utilities",
    "66": "Financial & insurance services",
    "70": "Real estate services",
    "71": "Architectural, engineering & surveying services",
    "72": "IT services: consulting, software dev & cloud",
    "73": "R&D and research consultancy services",
    "75": "Public administration & defense services",
    "77": "Forestry, horticultural & agricultural services",
    "79": "Business, management & legal consulting",
    "80": "Education & training services",
    "85": "Health & social work services",
    "90": "Sewage, refuse, cleaning & environmental services",
    "92": "Recreational, cultural & sporting services",
    "98": "Other community & personal services",
}


CPV_SHORT_LABELS: Dict[str, str] = {
    "03": "Agriculture & Forestry",
    "09": "Clean Energy",
    "14": "Materials & Metals",
    "15": "Food & Catering",
    "18": "Apparel & Gear",
    "22": "Publishing & Print",
    "24": "Lab Chemicals",
    "30": "Compute Hardware",
    "31": "Electrical Systems",
    "32": "Telecom & AV",
    "33": "Medical Devices",
    "34": "Vehicles & Fleet",
    "35": "Drones & Security",
    "37": "Sports & Craft",
    "38": "Lab Instruments",
    "39": "Furnishings",
    "42": "Industrial Machinery",
    "44": "Building Structures",
    "45": "Construction",
    "48": "Software Systems",
    "50": "Maintenance",
    "51": "Installation",
    "55": "Hospitality",
    "60": "Transport",
    "63": "Logistics",
    "64": "Telecom Services",
    "65": "Utilities",
    "66": "Finance & Insurance",
    "70": "Real Estate",
    "71": "Engineering Design",
    "72": "IT & Cloud",
    "73": "R&D Services",
    "75": "Public Admin",
    "77": "Environmental Care",
    "79": "Advisory",
    "80": "Education & Training",
    "85": "Health & Social",
    "90": "Waste & Cleaning",
    "92": "Culture & Media",
    "98": "Community Services",
}


def cpv_label(cpv_code: str) -> str:
    if not cpv_code:
        return "Unspecified CPV"
    div = str(cpv_code)[:2]
    return f"CPV {div} ({CPV_DIVISIONS.get(div, 'Public procurement')})"


def cpv_short_label(cpv_code: str) -> str:
    if not cpv_code:
        return "Public Goods"
    div = str(cpv_code)[:2]
    return CPV_SHORT_LABELS.get(div, f"CPV {div}")


# Explicit alias rules mapping multilingual buyer names -> canonical buyer_key
BUYER_ALIAS_PATTERNS: List[Tuple[str, str, str, str]] = [
    # (country_iso3_or_any, regex_pattern, canonical_key, display_name)
    ("FIN", r"\b(helsingin kaupunki|city of helsinki|helsingfors stad|stara|hkl)\b", "FI::city-of-helsinki", "City of Helsinki"),
    ("FIN", r"\b(helsingin seudun liikenne|hsl\b|hrt\b)", "FI::hsl", "HSL Helsinki Regional Transport"),
    ("FIN", r"\b(digi-\s*ja v[aä]est[oö]tietovirasto|dvv\b|digital and population data)", "FI::dvv", "Digital & Population Data Services Agency (DVV)"),
    ("FIN", r"\b(fintraffic|v[aä]yl[aä]virasto|liikenne-\s*ja viestint[aä]virasto|traficom)", "FI::fintraffic-transport", "Fintraffic / Finnish Transport Infrastructure"),
    ("FIN", r"\b(terveyden ja hyvinvoinnin laitos|thl\b|finnish institute for health)", "FI::thl", "Finnish Institute for Health and Welfare (THL)"),
    ("FIN", r"\b(kansalliskirjasto|helsingin yliopisto|university of helsinki|helsingfors universitet)", "FI::university-of-helsinki", "University of Helsinki"),
    ("FIN", r"\b(aalto-korkeakoulus[aä][aä]ti[oö]|aalto-yliopisto|aalto university|aalto universitet)", "FI::aalto-university", "Aalto University"),
    ("FIN", r"\b(opetushallitus|finnish national agency for education)", "FI::oph", "Finnish National Agency for Education (OPH)"),
    ("FIN", r"\b(tampereen korkeakoulus[aä][aä]ti[oö]|tampereen yliopisto|tampere university)", "FI::tampere-university", "Tampere University"),
    ("FIN", r"\b(oulun yliopisto|university of oulu)", "FI::university-of-oulu", "University of Oulu"),
    ("FIN", r"\b(turun yliopisto|university of turku)", "FI::university-of-turku", "University of Turku"),
    ("FIN", r"\b(teknologian tutkimuskeskus vtt|vtt\b)", "FI::vtt", "VTT Technical Research Centre of Finland"),
    ("FIN", r"\b(hus-yhtym[aä]|hus\b|helsingin ja uudenmaan sairaanhoitopiiri|helsinki university hospital)", "FI::hus", "HUS Helsinki University Hospital"),
    ("FIN", r"\b(tampereen kaupunki|city of tampere)", "FI::city-of-tampere", "City of Tampere"),
    ("FIN", r"\b(espoon kaupunki|city of espoo|esbo stad)", "FI::city-of-espoo", "City of Espoo"),
    ("NOR", r"\b(arbeids-\s*og velferdsetaten|arbeids-\s*og velferdsdirektoratet|\bnav\b)", "NO::nav", "NAV (Norwegian Labour & Welfare Administration)"),
    ("NOR", r"\b(digitaliseringsdirektoratet|digdir)", "NO::digdir", "Digitaliseringsdirektoratet (Digdir)"),
    ("SWE", r"\b(arbetsf[oö]rmedlingen)", "SE::arbetsformedlingen", "Arbetsförmedlingen (Swedish Public Employment Service)"),
    ("SWE", r"\b(karolinska institutet)", "SE::karolinska-institutet", "Karolinska Institutet"),
    ("SWE", r"\b(kungliga tekniska h[oö]gskolan|\bkth\b)", "SE::kth", "KTH Royal Institute of Technology"),
    ("SWE", r"\b(chalmers tekniska h[oö]gskola|chalmers university)", "SE::chalmers", "Chalmers University of Technology"),
    ("SWE", r"\b(region stockholm|stockholms l[aä]ns landsting)\b", "SE::region-stockholm", "Region Stockholm"),
    ("SWE", r"\b(trafikverket|swedish transport administration)\b", "SE::trafikverket", "Trafikverket"),
    ("SWE", r"\b(lunds universitet|lund university)\b", "SE::lund-university", "Lund University"),
    ("SWE", r"\b(uppsala universitet|uppsala university)\b", "SE::uppsala-university", "Uppsala University"),
    ("SWE", r"\b(g[oö]teborgs stad|city of gothenburg)\b", "SE::city-of-gothenburg", "City of Gothenburg"),
    ("DNK", r"\b(sundhedsdatastyrelsen)", "DK::sundhedsdatastyrelsen", "Sundhedsdatastyrelsen (Danish Health Data Authority)"),
    ("DNK", r"\b(danmarks tekniske universitet|\bdtu\b|technical university of denmark)", "DK::dtu", "Technical University of Denmark (DTU)"),
    ("ITA", r"\b(pagopa)", "IT::pagopa", "PagoPA S.p.A."),
    ("ITA", r"\b(politecnico di milano)", "IT::politecnico-di-milano", "Politecnico di Milano"),
    ("NLD", r"\b(technische universiteit delft|delft university of technology|\btu delft\b)", "NL::tu-delft", "TU Delft"),
    ("NLD", r"\b(ministerie van volksgezondheid|\brivm\b|cibg)", "NL::minvws", "Dutch Ministry of Health, Welfare & Sport (MinVWS)"),
    ("DEU", r"\b(gematik)", "DE::gematik", "gematik GmbH (German Digital Health Agency)"),
    ("DEU", r"\b(fraunhofer)", "DE::fraunhofer", "Fraunhofer-Gesellschaft"),
    ("FRA", r"\b(direction interminist[eé]rielle du num[eé]rique|dinum|minist[eè]re de la transformation)", "FR::dinum", "DINUM (French Interministerial Digital Directorate)"),
]

COUNTRY_ISO3_TO_ISO2 = {
    "FIN": "FI", "SWE": "SE", "NOR": "NO", "DNK": "DK", "EST": "EE",
    "NLD": "NL", "DEU": "DE", "ITA": "IT", "FRA": "FR", "ESP": "ES",
    "POL": "PL", "AUT": "AT", "BEL": "BE", "IRL": "IE", "PRT": "PT",
}


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)
    )


def canonicalize_buyer(raw_name: str, country_iso3: str) -> Tuple[str, str]:
    """Return (buyer_key, clean_display_name) for any public buyer."""
    if not raw_name:
        return f"{COUNTRY_ISO3_TO_ISO2.get(country_iso3, country_iso3 or 'EU')}::unknown", "Unknown Buyer"
    low = raw_name.lower().strip()
    for c_iso3, pattern, key, disp in BUYER_ALIAS_PATTERNS:
        if (c_iso3 == country_iso3 or not country_iso3) and re.search(pattern, low):
            return key, disp

    # Generic deterministic slug for all other buyers across Europe
    iso2 = COUNTRY_ISO3_TO_ISO2.get(country_iso3, (country_iso3 or "EU")[:2])
    cleaned = strip_accents(low)
    cleaned = re.sub(r"\b(oy|ab|oyj|as|a/s|gmbh|s\.p\.a\.|spa|bv|nv|sr|ry|ltd|plc)\b", " ", cleaned)
    cleaned = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    slug = cleaned[:64] or "buyer"
    return f"{iso2}::{slug}", raw_name.strip()


# External Stream 1: Public-Sector GitHub Orgs -> Canonical TED Buyer Key
GITHUB_GOV_ORGS = [
    {"org": "City-of-Helsinki", "buyer_key": "FI::city-of-helsinki", "buyer_name": "City of Helsinki", "country": "FIN"},
    {"org": "HSLdevcom", "buyer_key": "FI::hsl", "buyer_name": "HSL Helsinki Regional Transport", "country": "FIN"},
    {"org": "vrk-kpa", "buyer_key": "FI::dvv", "buyer_name": "Digital & Population Data Services Agency (DVV)", "country": "FIN"},
    {"org": "fintraffic", "buyer_key": "FI::fintraffic-transport", "buyer_name": "Fintraffic / Finnish Transport Infrastructure", "country": "FIN"},
    {"org": "THLfi", "buyer_key": "FI::thl", "buyer_name": "Finnish Institute for Health and Welfare (THL)", "country": "FIN"},
    {"org": "NatLibFi", "buyer_key": "FI::university-of-helsinki", "buyer_name": "University of Helsinki", "country": "FIN"},
    {"org": "Opetushallitus", "buyer_key": "FI::oph", "buyer_name": "Finnish National Agency for Education (OPH)", "country": "FIN"},
    {"org": "navikt", "buyer_key": "NO::nav", "buyer_name": "NAV (Norwegian Labour & Welfare Administration)", "country": "NOR"},
    {"org": "digdir", "buyer_key": "NO::digdir", "buyer_name": "Digitaliseringsdirektoratet (Digdir)", "country": "NOR"},
    {"org": "Jobtechdev", "buyer_key": "SE::arbetsformedlingen", "buyer_name": "Arbetsförmedlingen (Swedish Public Employment Service)", "country": "SWE"},
    {"org": "sundhedsdatastyrelsen", "buyer_key": "DK::sundhedsdatastyrelsen", "buyer_name": "Sundhedsdatastyrelsen (Danish Health Data Authority)", "country": "DNK"},
    {"org": "pagopa", "buyer_key": "IT::pagopa", "buyer_name": "PagoPA S.p.A.", "country": "ITA"},
    {"org": "minvws", "buyer_key": "NL::minvws", "buyer_name": "Dutch Ministry of Health, Welfare & Sport (MinVWS)", "country": "NLD"},
    {"org": "gematik", "buyer_key": "DE::gematik", "buyer_name": "gematik GmbH (German Digital Health Agency)", "country": "DEU"},
]

# External Stream 2: CORDIS EU Grant Beneficiaries -> Canonical TED Buyer Key
CORDIS_TARGETS = [
    {"query_term": "\"Aalto University\" OR \"Aalto-yliopisto\"", "match_sub": "aalto", "buyer_key": "FI::aalto-university", "buyer_name": "Aalto University", "country": "FIN"},
    {"query_term": "\"University of Helsinki\" OR \"Helsingin yliopisto\"", "match_sub": "helsinki", "buyer_key": "FI::university-of-helsinki", "buyer_name": "University of Helsinki", "country": "FIN"},
    {"query_term": "\"Tampere University\" OR \"Tampereen korkeakoulusaatio\"", "match_sub": "tampere", "buyer_key": "FI::tampere-university", "buyer_name": "Tampere University", "country": "FIN"},
    {"query_term": "\"University of Oulu\" OR \"Oulun yliopisto\"", "match_sub": "oulu", "buyer_key": "FI::university-of-oulu", "buyer_name": "University of Oulu", "country": "FIN"},
    {"query_term": "\"University of Turku\" OR \"Turun yliopisto\"", "match_sub": "turku", "buyer_key": "FI::university-of-turku", "buyer_name": "University of Turku", "country": "FIN"},
    {"query_term": "\"VTT Technical Research Centre\"", "match_sub": "vtt", "buyer_key": "FI::vtt", "buyer_name": "VTT Technical Research Centre of Finland", "country": "FIN"},
    {"query_term": "\"Helsinki University Hospital\" OR \"HUS-yhtyma\"", "match_sub": "hus", "buyer_key": "FI::hus", "buyer_name": "HUS Helsinki University Hospital", "country": "FIN"},
    {"query_term": "\"City of Helsinki\" OR \"Helsingin kaupunki\"", "match_sub": "helsinki", "buyer_key": "FI::city-of-helsinki", "buyer_name": "City of Helsinki", "country": "FIN"},
    {"query_term": "\"City of Tampere\" OR \"Tampereen kaupunki\"", "match_sub": "tampere", "buyer_key": "FI::city-of-tampere", "buyer_name": "City of Tampere", "country": "FIN"},
    {"query_term": "\"City of Espoo\" OR \"Espoon kaupunki\"", "match_sub": "espoo", "buyer_key": "FI::city-of-espoo", "buyer_name": "City of Espoo", "country": "FIN"},
    {"query_term": "\"Karolinska Institutet\"", "match_sub": "karolinska", "buyer_key": "SE::karolinska-institutet", "buyer_name": "Karolinska Institutet", "country": "SWE"},
    {"query_term": "\"KTH Royal Institute\" OR \"Kungliga Tekniska\"", "match_sub": "kth", "buyer_key": "SE::kth", "buyer_name": "KTH Royal Institute of Technology", "country": "SWE"},
    {"query_term": "\"Chalmers University of Technology\"", "match_sub": "chalmers", "buyer_key": "SE::chalmers", "buyer_name": "Chalmers University of Technology", "country": "SWE"},
    {"query_term": "\"Technical University of Denmark\" OR \"Danmarks Tekniske Universitet\"", "match_sub": "denmark", "buyer_key": "DK::dtu", "buyer_name": "Technical University of Denmark (DTU)", "country": "DNK"},
    {"query_term": "\"Delft University of Technology\" OR \"Technische Universiteit Delft\"", "match_sub": "delft", "buyer_key": "NL::tu-delft", "buyer_name": "TU Delft", "country": "NLD"},
    {"query_term": "\"Politecnico di Milano\"", "match_sub": "milano", "buyer_key": "IT::politecnico-di-milano", "buyer_name": "Politecnico di Milano", "country": "ITA"},
]

# External Stream 3: Swedish Public-Sector Hiring Precursors (JobTech API) -> Canonical TED Buyer Key
JOBTECH_PUBLIC_EMPLOYERS = [
    {"query": "Karolinska Institutet", "match_sub": "karolinska", "buyer_key": "SE::karolinska-institutet", "buyer_name": "Karolinska Institutet"},
    {"query": "Kungliga Tekniska Högskolan", "match_sub": "kth", "buyer_key": "SE::kth", "buyer_name": "KTH Royal Institute of Technology"},
    {"query": "Chalmers", "match_sub": "chalmers", "buyer_key": "SE::chalmers", "buyer_name": "Chalmers University of Technology"},
    {"query": "Arbetsförmedlingen", "match_sub": "arbetsförmedlingen", "buyer_key": "SE::arbetsformedlingen", "buyer_name": "Arbetsförmedlingen (Swedish Public Employment Service)"},
    {"query": "Region Stockholm", "match_sub": "stockholm", "buyer_key": "SE::region-stockholm", "buyer_name": "Region Stockholm"},
    {"query": "Trafikverket", "match_sub": "trafikverket", "buyer_key": "SE::trafikverket", "buyer_name": "Trafikverket"},
    {"query": "Lunds universitet", "match_sub": "lunds universitet", "buyer_key": "SE::lund-university", "buyer_name": "Lund University"},
    {"query": "Uppsala universitet", "match_sub": "uppsala universitet", "buyer_key": "SE::uppsala-university", "buyer_name": "Uppsala University"},
    {"query": "Göteborgs Stad", "match_sub": "göteborg", "buyer_key": "SE::city-of-gothenburg", "buyer_name": "City of Gothenburg"},
]

# External Stream 4: Finnish Government / Ministry Reform Registry (Hankeikkuna) -> Agency TED Buyer Key
HANKEIKKUNA_PREFIX_MAP = {
    "LVM": ("FI::fintraffic-transport", "Fintraffic / Finnish Transport Infrastructure"),
    "STM": ("FI::thl", "Finnish Institute for Health and Welfare (THL)"),
    "OKM": ("FI::oph", "Finnish National Agency for Education (OPH)"),
    "VM": ("FI::dvv", "Digital & Population Data Services Agency (DVV)"),
}
