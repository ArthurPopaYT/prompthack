"""Normalize derived scorecard fields and validate the analysis-to-viewer contract.

Run ``python scripts/validate_scorecard.py`` to validate without writing, or pass
``--write`` to sync engine lifts and normalize the documented example fields.
Analysis result metrics remain owned by analysis/results; this script does not
recalculate those results from presentation examples.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCORECARD_PATH = ROOT / "outputs" / "scorecard.json"
ENGINE_RULES_PATH = ROOT / "outputs" / "rules.json"
GROUPED_ROW_ID = "buyer_size_advisor"
SIGNAL_COUNTING = {
    "rule_rows": 17,
    "signals_tested": 18,
    "grouped_rows": [
        {
            "id": GROUPED_ROW_ID,
            "signals": ["Buyer size", "advisor hired"],
            "signal_count": 2,
        }
    ],
    "explanation": (
        "The 17 displayed rule rows cover 18 tested signals because Buyer size and advisor hired "
        "are grouped in one row."
    ),
}
TIERS = {"use", "who", "not_proven", "pending"}
TOP_LEVEL_REQUIRED = {
    "schema_version", "generated_at", "generated_by", "status", "headline", "story", "rules", "live_lists"
}
RULE_REQUIRED = {"id", "name", "signal", "predicts", "tier", "source", "examples"}
HEADLINE_REQUIRED = {
    "signals_tested", "signals_passed", "best_rule_id", "best_hit_rate", "best_baseline_rate",
    "best_median_lead_months", "open_live_count", "open_live_label",
}
STORY_REQUIRED = {
    "rule_id", "buyer", "country", "title", "signal_date", "signal_ref", "signal_url",
    "expected_window_start", "expected_window_end", "expected_median_date", "pitch", "next_steps",
}
EXAMPLE_REQUIRED = {
    "buyer", "country", "signal_date", "signal_ref", "signal_url", "signal_title",
    "tender_date", "tender_ref", "tender_url", "tender_title", "lag_days", "note",
}


def read_json(path: Path) -> Any:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def _date_or_none(value: Any) -> bool:
    if value is None:
        return True
    if not isinstance(value, str) or len(value) != 10:
        return False
    try:
        from datetime import date
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def normalize(scorecard: dict[str, Any], engine_rules: list[dict[str, Any]]) -> None:
    by_playbook = {str(rule["playbook_id"]): rule for rule in engine_rules if rule.get("playbook_id")}
    for rule in scorecard.get("rules", []):
        engine_id = rule.get("engine_rule")
        engine = by_playbook.get(str(engine_id)) if engine_id else None
        rule["engine_lift"] = engine.get("lift") if engine else None

    scorecard["signal_counting"] = SIGNAL_COUNTING
    scorecard["generated_by"] = (
        "analysis/results + docs/scorecard_format.md; scripts/validate_scorecard.py syncs and validates derived fields"
    )

    insurance = next((rule for rule in scorecard.get("rules", []) if rule.get("id") == "insurance_end"), None)
    if insurance:
        for example in (insurance.get("examples") or {}).get("misses", []):
            modeled_date = example.get("predicted_end_date")
            modeled_note = "modeled contract end" in str(example.get("note") or "").lower()
            modeled_title = "predicted contract end" in str(example.get("signal_title") or "").lower()
            if (modeled_date or modeled_note or modeled_title) and not (example.get("signal_ref") or example.get("signal_url")):
                example["predicted_end_date"] = modeled_date or example.get("signal_date")
                example["signal_date"] = None

    no_winner = next((rule for rule in scorecard.get("rules", []) if rule.get("id") == "no_winner"), None)
    if no_winner:
        no_winner["example_selection"] = (
            "Illustrative hits were selected by title similarity and deduplicated by buyer; "
            "this relevance-selected set is not a random sample."
        )


def validate(scorecard: dict[str, Any], engine_rules: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    if not isinstance(scorecard, dict):
        return ["scorecard root must be an object"]
    missing = TOP_LEVEL_REQUIRED - set(scorecard)
    if missing:
        errors.append(f"missing top-level fields: {sorted(missing)}")
    if scorecard.get("schema_version") != 1:
        errors.append("schema_version must be 1")
    if scorecard.get("status") != "final":
        errors.append('status must be "final"')
    try:
        from datetime import date
        date.fromisoformat(str(scorecard.get("generated_at", "")))
    except ValueError:
        errors.append("generated_at must be an ISO date")
    if not isinstance(scorecard.get("generated_by"), str) or not scorecard.get("generated_by"):
        errors.append("generated_by must be a non-empty string")

    headline = scorecard.get("headline")
    if not isinstance(headline, dict):
        errors.append("headline must be an object")
        headline = {}
    if HEADLINE_REQUIRED - set(headline):
        errors.append(f"headline missing fields: {sorted(HEADLINE_REQUIRED - set(headline))}")
    for metric in ("best_hit_rate", "best_baseline_rate"):
        value = headline.get(metric)
        if not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 1:
            errors.append(f"headline.{metric} must be between 0 and 1")
    for metric in ("signals_tested", "signals_passed", "open_live_count"):
        if not isinstance(headline.get(metric), int) or headline[metric] < 0:
            errors.append(f"headline.{metric} must be a non-negative integer")
    if not isinstance(scorecard.get("live_lists"), list):
        errors.append("live_lists must be a list")
    story = scorecard.get("story")
    if story is not None:
        if not isinstance(story, dict) or STORY_REQUIRED - set(story):
            errors.append(f"story must contain fields: {sorted(STORY_REQUIRED)}")
        else:
            if not _date_or_none(story.get("signal_date")) or not _date_or_none(story.get("expected_window_start")) or not _date_or_none(story.get("expected_window_end")):
                errors.append("story dates must use YYYY-MM-DD")
            if not str(story.get("signal_url") or "").startswith("https://"):
                errors.append("story.signal_url must use https")

    rules = scorecard.get("rules")
    if not isinstance(rules, list):
        errors.append("rules must be a list")
        return errors
    if len(rules) != SIGNAL_COUNTING["rule_rows"]:
        errors.append(f"expected 17 rule rows, got {len(rules)}")
    ids = [str(rule.get("id", "")) for rule in rules if isinstance(rule, dict)]
    if len(ids) != len(rules) or any(not item for item in ids) or len(set(ids)) != len(ids):
        errors.append("every rule row needs a unique, non-empty id")
    grouped = [rule for rule in rules if isinstance(rule, dict) and rule.get("id") == GROUPED_ROW_ID]
    if len(grouped) != 1 or "buyer size" not in grouped[0].get("name", "").lower() or "advisor hired" not in grouped[0].get("name", "").lower():
        errors.append('the single grouped row must be "Buyer size; advisor hired" (buyer_size_advisor)')
    if scorecard.get("signal_counting") != SIGNAL_COUNTING:
        errors.append("signal_counting must explain 18 tested signals across 17 rows and identify the grouped row")
    if headline.get("signals_tested") != 18:
        errors.append("headline.signals_tested must be 18")
    if headline.get("signals_passed") != 3:
        errors.append("headline.signals_passed must be 3 (no-winner, PIN stated launch date, insurance end date; reforms are Who to watch)")

    engine_by_playbook = {str(rule.get("playbook_id")): rule for rule in engine_rules if rule.get("playbook_id")}
    for rule in rules:
        if not isinstance(rule, dict):
            errors.append("each rule must be an object")
            continue
        missing_rule = RULE_REQUIRED - set(rule)
        if missing_rule:
            errors.append(f"{rule.get('id', '?')}: missing fields {sorted(missing_rule)}")
        if rule.get("tier") not in TIERS:
            errors.append(f"{rule.get('id', '?')}: invalid tier")
        if rule.get("source") not in {"analysis", "engine"}:
            errors.append(f"{rule.get('id', '?')}: source must be analysis or engine")
        for metric in ("lift", "hit_rate", "baseline_rate", "engine_lift"):
            value = rule.get(metric)
            if value is not None and (not isinstance(value, (int, float)) or not math.isfinite(value)):
                errors.append(f"{rule.get('id', '?')}: {metric} must be a finite number or null")
            elif metric in {"hit_rate", "baseline_rate"} and value is not None and not 0 <= value <= 1:
                errors.append(f"{rule.get('id', '?')}: {metric} must be between 0 and 1")
        engine_id = rule.get("engine_rule")
        expected = engine_by_playbook.get(str(engine_id)) if engine_id else None
        expected_lift = expected.get("lift") if expected else None
        if rule.get("engine_lift") != expected_lift:
            errors.append(f"{rule.get('id', '?')}: engine_lift is not synced from outputs/rules.json")
        examples = rule.get("examples")
        if not isinstance(examples, dict) or not isinstance(examples.get("hits"), list) or not isinstance(examples.get("misses"), list):
            errors.append(f"{rule.get('id', '?')}: examples must contain hits and misses lists")
            continue
        for kind in ("hits", "misses"):
            for index, example in enumerate(examples[kind]):
                prefix = f"{rule.get('id', '?')} {kind}[{index}]"
                if not isinstance(example, dict):
                    errors.append(f"{prefix}: must be an object")
                    continue
                absent = EXAMPLE_REQUIRED - set(example)
                if absent:
                    errors.append(f"{prefix}: missing fields {sorted(absent)}")
                if not _date_or_none(example.get("signal_date")):
                    errors.append(f"{prefix}: signal_date must be an ISO date or null")
                if not _date_or_none(example.get("predicted_end_date")):
                    errors.append(f"{prefix}: predicted_end_date must be an ISO date or null")
                for date_field in ("tender_date",):
                    if not _date_or_none(example.get(date_field)):
                        errors.append(f"{prefix}: {date_field} must be an ISO date or null")
                for url_field in ("signal_url", "tender_url"):
                    url = example.get(url_field)
                    if url is not None and (not isinstance(url, str) or not url.startswith("https://")):
                        errors.append(f"{prefix}: {url_field} must use https or be null")
                if kind == "hits" and not all(example.get(key) for key in ("signal_date", "signal_url", "tender_date", "tender_url")):
                    errors.append(f"{prefix}: hits need dated signal and tender source URLs")
                if kind == "misses" and rule.get("id") == "insurance_end":
                    note = str(example.get("note") or "").lower()
                    title = str(example.get("signal_title") or "").lower()
                    is_modeled = "modeled contract end" in note or "predicted contract end" in title
                    if is_modeled and (example.get("signal_date") is not None or not example.get("predicted_end_date")):
                        errors.append(f"{prefix}: modeled contract dates belong in predicted_end_date, not signal_date")
                if kind == "misses" and any(example.get(key) is not None for key in ("tender_date", "tender_ref", "tender_url", "tender_title", "lag_days")):
                    errors.append(f"{prefix}: miss examples must not contain a tender outcome")

    no_winner = next((rule for rule in rules if isinstance(rule, dict) and rule.get("id") == "no_winner"), {})
    if not no_winner.get("example_selection"):
        errors.append("no_winner must disclose title-similarity selection and buyer deduplication")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="write normalized derived fields before validation")
    args = parser.parse_args()
    scorecard = read_json(SCORECARD_PATH)
    engine_rules = read_json(ENGINE_RULES_PATH)
    if not isinstance(engine_rules, list):
        raise SystemExit("outputs/rules.json must contain a list")
    if args.write:
        normalize(scorecard, engine_rules)
        SCORECARD_PATH.write_text(
            json.dumps(scorecard, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8"
        )
    errors = validate(scorecard, engine_rules)
    if errors:
        raise SystemExit("SCORECARD CHECK FAILED:\n- " + "\n- ".join(errors))
    mode = "normalized and validated" if args.write else "validated"
    print(f"Scorecard {mode}: {len(scorecard['rules'])} rows cover {scorecard['headline']['signals_tested']} signals; engine lifts match outputs/rules.json.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
