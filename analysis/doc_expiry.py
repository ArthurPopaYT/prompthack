"""Ground truth from the buyers' own words: tender documents that state when the CURRENT contract ends.
Lead time = (stated end of current contract) - (publication date of the new tender)."""
import re, pandas as pd, pyarrow.parquet as pq, sys
DATA = sys.argv[1] if len(sys.argv) > 1 else "../data/hf"
n = pd.read_parquet(f"{DATA}/notices.parquet", columns=["tender_id","notice_type","published_at","country","buyer_name","cpv_codes","title"])
first = n[n.notice_type=="competition"].sort_values("published_at").drop_duplicates("tender_id").set_index("tender_id")
D = r"(\d{1,2})[./-](\d{1,2})[./-](20\d\d)|(20\d\d)-(\d{2})-(\d{2})|(\d{1,2})\.?\s+(januari|februari|mars|april|maj|juni|juli|augusti|september|oktober|november|december|januar|februar|marts|mai|juni|juli|august|oktober|desember|tammikuuta|helmikuuta|maaliskuuta|huhtikuuta|toukokuuta|kesäkuuta|heinäkuuta|elokuuta|syyskuuta|lokakuuta|marraskuuta|joulukuuta|january|february|march|may|june|july|october|december)\s+(20\d\d)"
CUR = (r"(nuvarande|befintlig[ta]?|gällande)\s+avtal|nykyi\w*\s+sopimu|voimassa\s+oleva\w*\s+sopimu|nuværende\s+(aftale|kontrakt)|eksisterende\s+(aftale|kontrakt)|"
       r"dagens\s+(avtale|kontrakt)|eksisterende\s+avtale|gjeldende\s+(avtale|kontrakt)|current\s+(contract|agreement|framework)|existing\s+(contract|agreement)")
END = r"(löper\s+ut|upphör|går\s+ut|gäller\s+(till|t\.o\.m)|päättyy|voimassa\s+\S+\s*asti|udløber|ophører|utløper|går\s+ut|expires?|ends?|terminat)"
pat = re.compile(rf"(?is)(?:{CUR}).{{0,120}}?(?:{END}).{{0,60}}?(?:{D})")
MON = {m:i%12+1 for i,m in enumerate("januari februari mars april maj juni juli augusti september oktober november december".split())}
MON.update({"januar":1,"februar":2,"marts":3,"mai":5,"august":8,"desember":12,"january":1,"february":2,"march":3,"may":5,"june":6,"july":7,"october":10,"december":12})
MON.update({m:i+1 for i,m in enumerate("tammikuuta helmikuuta maaliskuuta huhtikuuta toukokuuta kesäkuuta heinäkuuta elokuuta syyskuuta lokakuuta marraskuuta joulukuuta".split())})
def parse(m):
    g = m.groups()[-9:]
    try:
        if g[0]: return pd.Timestamp(int(g[2]), int(g[1]), int(g[0]))
        if g[3]: return pd.Timestamp(int(g[3]), int(g[4]), int(g[5]))
        if g[6]: return pd.Timestamp(int(g[8]), MON[g[7].lower()], int(g[6]))
    except Exception: return None
rows = []
pf = pq.ParquetFile(f"{DATA}/documents.parquet")
for b in pf.iter_batches(columns=["tender_id","filename","text"], batch_size=2000):
    for tid, fn, txt in zip(*[b.column(i).to_pylist() for i in range(3)]):
        if not txt or tid not in first.index: continue
        for m in pat.finditer(txt):
            dte = parse(m)
            if dte is not None and 2020 <= dte.year <= 2035:
                rows.append((tid, fn, dte, re.sub(r"\s+"," ",m.group(0))[:220])); break
r = pd.DataFrame(rows, columns=["tender_id","filename","stated_end","quote"]).drop_duplicates("tender_id")
r = r.join(first, on="tender_id")
r["lead_months"] = ((r.stated_end - r.published_at.dt.tz_localize(None)).dt.days/30.44).round(1)
r["div"] = r.cpv_codes.map(lambda c: c[0][:2] if c is not None and len(c) else None)
r.to_csv("results/doc_expiry.csv", index=False)
print("tenders whose documents state when the current contract ends:", len(r), "of", first.index.isin(set(pf.read(columns=['tender_id']).column(0).to_pylist())).sum())
print(r.lead_months.describe(percentiles=[.1,.25,.5,.75,.9]).round(1).to_string())
print("\nshare of new tenders published BEFORE the old contract ends:", f"{(r.lead_months>0).mean():.0%}")
print("by country:", r.country.value_counts().head(8).to_dict())
