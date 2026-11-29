"""TED pulls for the no-winner and modification tests (cancel_test.py, cancel_radar_now.py)."""
import ted_pull
F = ["publication-number", "publication-date", "notice-type", "buyer-name", "buyer-country", "classification-cpv",
     "notice-title", "BT-142-LotResult", "winner-selection-status", "framework-agreement-lot", "BT-36-Lot",
     "contract-duration-end-date-lot", "total-value", "total-value-cur"]
AWARDS = "notice-type IN (can-standard can-social can-desg can-tran) AND buyer-country IN (FIN SWE DNK NOR)"
ted_pull.pull(f"{AWARDS} AND publication-date>=20231101<=20250630", "raw/results_nordic_2023_2025.jsonl", F)
ted_pull.pull("notice-type IN (can-modif) AND buyer-country IN (FIN SWE DNK NOR) AND publication-date>=20240101<=20250630",
              "raw/modif_nordic_2024_2025.jsonl", F + ["modification-previous-notice-identifier", "change-reason-code"])
ted_pull.pull(f"{AWARDS} AND publication-date>=20260501<=20261127", "raw/results_nordic_2026.jsonl", F)
# For verify_bt144_bt127.py: non-award reasons (BT-144) and PINs with a stated planned publication date (BT-127)
ted_pull.pull(f"{AWARDS} AND publication-date>=20231101<=20250630", "raw/results_bt144.jsonl",
              ["publication-number", "publication-date", "notice-type", "buyer-name", "buyer-country", "classification-cpv",
               "notice-title", "BT-142-LotResult", "BT-144-LotResult"])
ted_pull.pull("notice-type IN (pin-only) AND buyer-country IN (FIN SWE DNK NOR) AND publication-date>=20231101<=20251130",
              "raw/pins_bt127.jsonl", ["publication-number", "publication-date", "notice-type", "buyer-name", "buyer-country",
                                       "classification-cpv", "notice-title", "BT-127-notice", "future-notice"])
