"""Job ads from Arbetsförmedlingen's public historical ads API (JobTech), Jul 2024 - Jun 2025.
Two role families: procurement staff, and construction/investment project managers."""
import json, urllib.request, urllib.parse, pandas as pd, time
Q = {"procurement": ["upphandlare", "inköpare", "upphandlingsspecialist", "upphandlingsjurist"],
     "construction_pm": ["byggprojektledare", "projektledare bygg", "projektledare investering", "projektchef bygg", "byggledare"]}
rows = []
for fam, qs in Q.items():
    for q in qs:
        off = 0
        while off < 2000:
            u = "https://historical.api.jobtechdev.se/search?" + urllib.parse.urlencode(
                {"q": q, "historical-from": "2024-07-01T00:00:00", "historical-to": "2025-06-30T23:59:59", "limit": 100, "offset": off})
            for a in range(3):
                try: d = json.load(urllib.request.urlopen(u, timeout=120)); break
                except Exception: time.sleep(3)
            else: break
            for h in d.get("hits", []):
                rows.append(dict(family=fam, q=q, id=h["id"], headline=h.get("headline"), employer=(h.get("employer") or {}).get("name"),
                                 published=h.get("publication_date"), municipality=((h.get("workplace_address") or {}).get("municipality"))))
            if len(d.get("hits", [])) < 100: break
            off += 100
j = pd.DataFrame(rows).drop_duplicates(["family", "id"]); j.to_csv("jobs/ads_2024_2025.csv", index=False)
print(j.groupby("family").size().to_dict()); print(j.employer.value_counts().head(10).to_dict())
