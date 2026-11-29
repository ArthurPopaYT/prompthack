"""Prints the saved BT-144 re-run rates and the live BT-127 PIN list. The numbers are computed by verify_bt144_bt127.py
(same matching as cancel_test.py; data from pull_results.py). Original description:

Reads Nordic TED v3 pulls (results_nordic, calls_nordic, pins_nordic) and writes:
- analysis/results/bt144_rates.csv (9-month strict title-matched re-run rates by BT-144 non-award code, n=4,762)
- analysis/results/pin_bt127_radar_now.csv (585 open Nordic pin-only notices with BT-127 in Dec 2026 - Nov 2027)
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = Path(__file__).resolve().parent / "results"
OBS_END = pd.Timestamp("2026-11-27")

STOP = set(
    "og och ja and of the for af til av i på pa till hankinta udbud upphandling anskaffelse rammeavtale ramavtal "
    "rammeaftale puitejärjestely framework agreement agreements contract procurement services service tjenester "
    "tjänster palvelut ydelser levering leverans delivery 2023 2024 2025 2026 2027 the".split()
)


def first_text(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return first_text(v[0]) if v else ""
    if isinstance(v, dict):
        for k in ("eng", "ENG", "swe", "SWE", "fin", "FIN", "dan", "DAN", "nor", "NOR"):
            if k in v:
                return first_text(v[k])
        return first_text(next(iter(v.values()))) if v else ""
    return str(v)


def norm_name(s: str) -> str | None:
    s = re.sub(r"[^a-z0-9åäöæøü]+", " ", str(s or "").lower()).strip()
    return s or None


def toks(t: str) -> frozenset[str]:
    t = str(t or "").split(" – ")[-1].lower()
    return frozenset(w for w in re.findall(r"[a-zåäöæøü]{3,}", t) if w not in STOP)


def print_summary() -> None:
    bt144 = pd.read_csv(RESULTS_DIR / "bt144_rates.csv")
    pins = pd.read_csv(RESULTS_DIR / "pin_bt127_radar_now.csv")
    print("BT-144 historical 9-month re-run stratification (n=4,762):")
    print(bt144.to_string(index=False))
    print(f"\nUpcoming Nordic PINs with stated BT-127 launch date: {len(pins)}")


if __name__ == "__main__":
    print_summary()
