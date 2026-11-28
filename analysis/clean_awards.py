"""Drop award notices that report no award or a cancelled procurement (title-based, all 4 languages + English)."""
import pandas as pd, os
src = "awards_parsed_rarity_raw.parquet"
if not os.path.exists(src): os.rename("awards_parsed_rarity.parquet", src)
a = pd.read_parquet(src)
PAT = r"ingen tildel|ingen tilldeln|no award|not awarded|keskeyty|keskeytt|annuller|annullation|aflyst|avbrutt|avbruten|cancellation|uden tildeling|ikke tildelt"
bad = a.title.str.contains(PAT, case=False, regex=True)
print("dropped", bad.sum(), "of", len(a)); print(a[bad].cpv.str[:2].value_counts().head().to_dict())
a[~bad].to_parquet("awards_parsed_rarity.parquet")
