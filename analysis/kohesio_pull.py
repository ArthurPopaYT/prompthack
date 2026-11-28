"""EU cohesion-fund projects (Kohesio, European Commission) for Swedish municipal beneficiaries."""
import json, urllib.request, urllib.parse, pandas as pd, time
b = pd.read_csv("kohesio/beneficiaries_se_ids.csv")
m = b[b.label.str.contains(r"(?i)kommun\b|\bstad\b", regex=True) & (b.countryCode == "SE")]
rows = []
for _, r in m.iterrows():
    u = "https://kohesio.ec.europa.eu/api/beneficiaries/projects?" + urllib.parse.urlencode({"id": r["id"], "language": "en"})
    for a in range(3):
        try: d = json.load(urllib.request.urlopen(u, timeout=120)); break
        except Exception: time.sleep(3)
    else: continue
    for p in d.get("projects", []):
        rows.append(dict(beneficiary=r["label"], project=p.get("label") or p.get("projectLabel"), start=p.get("startTime"),
                         end=p.get("endTime"), eu_budget=p.get("euBudget"), total_budget=p.get("budget"), fund=p.get("fundLabel"), raw=json.dumps(p)[:500]))
pd.DataFrame(rows).to_csv("kohesio/projects_municipal_se.csv", index=False)
print(len(rows), "projects for", m.shape[0], "municipal beneficiaries")
