"""Fetch complete 2025-2026 TED notices for all tracked public buyers so zero right-truncation occurs."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx
import pandas as pd
from src.ingest import DATA_DIR, fetch_ted_query

df = pd.read_parquet(DATA_DIR / "ted_notices.parquet")
print("Before topup 2025-2026 count:", (df["pub_date"] >= "2025-01-01").sum())

queries = [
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
]

new_rows = []
with httpx.Client(timeout=25.0, follow_redirects=True) as client:
    for tag, q, lim in queries:
        r = fetch_ted_query(client, q, lim, tag)
        print(f"  {tag}: fetched {len(r)}")
        new_rows.extend(r)

if new_rows:
    extra_df = pd.DataFrame(new_rows)
    combined = pd.concat([df, extra_df], ignore_index=True).drop_duplicates(subset=["pub_number"]).sort_values("pub_date").reset_index(drop=True)
    combined.to_parquet(DATA_DIR / "ted_notices.parquet", index=False)
    print(f"Updated TED corpus: {len(df)} -> {len(combined)} unique notices (2025-2026 count: {(combined['pub_date'] >= '2025-01-01').sum()})")
