"""Offline checks for the "What do you sell?" pipeline data and the Art. 40 brief inputs.

Run: uv run python scripts/verify_pipeline.py
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.entities import CPV_SHORT_LABELS  # noqa: E402
from src.notice_details import DETAILS_PATH, NON_AWARD_REASON, SUPPLIER_ANGLE  # noqa: E402
from src.pipeline import (  # noqa: E402
    BT144_RATES_PATH, COUNTRY_LEXICON, OPEN_LIST_PATH, PIN_BT127_PATH,
    SUPPLIER_LEXICON, TED_PATH, build_comparables, load_bt144_rates, load_open_list, load_pin_bt127_list,
)

required_artifacts = (OPEN_LIST_PATH, PIN_BT127_PATH, BT144_RATES_PATH, TED_PATH, DETAILS_PATH)
missing_artifacts = [str(path.relative_to(Path(__file__).resolve().parent.parent)) for path in required_artifacts if not path.is_file()]
assert not missing_artifacts, f"required pipeline artifacts missing: {missing_artifacts}"

# Lexicon: every term maps to a known CPV division / ISO3 country.
bad_cpv = {t: d for t, ds in SUPPLIER_LEXICON.items() for d in ds if d not in CPV_SHORT_LABELS}
assert not bad_cpv, f"unknown CPV divisions in lexicon: {bad_cpv}"
assert all(len(c) == 3 and c.isupper() for cs in COUNTRY_LEXICON.values() for c in cs)
print(f"  lexicon: {len(SUPPLIER_LEXICON)} product terms, {len(COUNTRY_LEXICON)} place terms, all map to known codes")

rows = load_open_list()
assert len(rows) == 1208, f"expected 1,208 open no-winner procedures, got {len(rows)}"
assert len({r[7] for r in rows}) == len(rows), "duplicate TED refs in open list"
assert all(len(r[3]) == 2 and r[3].isdigit() for r in rows)
assert all(r[5] is None or r[6] is not None for r in rows), "value without currency"
print(f"  open list: {len(rows)} procedures, {sum(1 for r in rows if r[5] is not None)} with a disclosed value")

comps = build_comparables()
assert comps, "no comparables found"
for c in comps:
    assert c["fail_date"] < c["rerun_date"], f"temporal violation {c['fail_ref']}"
    assert 14 <= c["lag_days"] <= 274
print(f"  comparables: {len(comps)} dated 0-bid -> re-run pairs, all re-run 14-274 days after the failure")

# Every open procedure has cached XML details with a labelled reason (so briefs work offline).
details_payload = json.loads(DETAILS_PATH.read_text(encoding="utf-8"))
assert isinstance(details_payload.get("notices"), dict), "notice_details.json missing notices object"
details = details_payload["notices"]
missing = [r[7] for r in rows if r[7] not in details]
assert not missing, f"{len(missing)} open procedures not cached, e.g. {missing[:3]}"
unlabelled = sorted({d["non_award_reason"] for d in details.values()
                     if d.get("non_award_reason") and d["non_award_reason"] not in NON_AWARD_REASON})
assert not unlabelled, f"reason codes without a label: {unlabelled}"
assert set(NON_AWARD_REASON) <= set(SUPPLIER_ANGLE), "every reason needs a supplier angle"
assert all("procedure_type" in details[r[7]] for r in rows)
pin_rows = load_pin_bt127_list()
assert len(pin_rows) >= 500, f"expected >=500 upcoming BT-127 PINs, got {len(pin_rows)}"
assert all(r[0] < r[1] and r[1] >= "2026-11-28" for r in pin_rows), "upcoming PINs must have future BT-127 dates"
bt144 = load_bt144_rates()
assert 0.20 < bt144.get("tch-pr-error", 0) < 0.30 and bt144.get("no-rece", 1) < bt144.get("tch-pr-error", 0), "BT-144 rates must match analysis/verify_bt144_bt127.py"
print(f"  notice cache: all {len(rows)} open procedures cached with BT-144 re-run rates; {len(pin_rows)} upcoming BT-127 PINs verified")

print("PIPELINE CHECKS PASSED")
