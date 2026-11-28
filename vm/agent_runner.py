"""SignalBefore watchdog runner v3 (runs inside each Maritime agent box; stdlib only, Python 3.10+).

Persistent memory on the agent's /data disk (survives sleep, restart and redeploy):
  /data/seen_signals.json        every TED publication number this agent has ever matched (dedup set)
  /data/runs.jsonl               append-only log: one JSON line per sweep (time, trigger, counts, new notices)
  /data/briefings/<UTC>.md       one human-readable briefing per sweep: what is NEW since the previous run
  /data/latest_alerts.json       last sweep summary (kept for the v1 API)

Commands:
  --sweep [--trigger cron|manual|verify]   poll TED, update memory, write a briefing, print a JSON summary
  --memory                                 print run history, the diff between the last two runs and the latest briefing
  --ask "question"                         grounded answer from /data (OpenRouter if a key is set)
"""
from __future__ import annotations

import argparse
import json
import os
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("WATCHDOG_DATA_DIR", "/data"))
PROFILE_PATH = DATA_DIR / "profile.json"
SEED_PATH = DATA_DIR / "watchlist_seed.json"
SEEN_PATH = DATA_DIR / "seen_signals.json"
ALERTS_PATH = DATA_DIR / "latest_alerts.json"
RUNS_PATH = DATA_DIR / "runs.jsonl"
BRIEF_DIR = DATA_DIR / "briefings"
RUNNER_VERSION = 3
LOOKBACK_DAYS = 14
TED_PAGE_SIZE = 250
DEFAULT_MAX_TED_PAGES = 10
ACTIONABLE_NOTICE_TYPE_PREFIXES = ("cn-", "can-", "pin-", "veat-", "modif-")
ACTIONABLE_NOTICE_TYPES = {"qu", "subco"}


def load_json(path: Path, default):
    # utf-8-sig tolerates a byte-order mark (files edited on Windows); a corrupt file falls back to the default.
    try:
        return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default
    except Exception:
        return default


def pick(obj) -> str:
    """TED multilingual field -> one string (English first)."""
    if isinstance(obj, dict):
        val = obj.get("eng") or next(iter(obj.values()), "")
    else:
        val = obj
    if isinstance(val, list):
        val = val[0] if val else ""
    return str(val or "")


def read_runs() -> list:
    if not RUNS_PATH.exists():
        return []
    out = []
    for line in RUNS_PATH.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def notice_type_code(value) -> str:
    return pick(value).strip().lower()


def is_actionable_notice_type(value) -> bool:
    code = notice_type_code(value)
    return code in ACTIONABLE_NOTICE_TYPES or code.startswith(ACTIONABLE_NOTICE_TYPE_PREFIXES)


def fetch_ted(profile: dict, now: datetime, max_pages: int | None = None) -> dict:
    """Fetch TED pages with an explicit result cap and expose cursor/coverage metadata."""
    countries = " ".join(profile.get("countries") or ["FIN", "SWE"])
    since = (now - timedelta(days=LOOKBACK_DAYS)).strftime("%Y%m%d")
    if max_pages is None:
        try:
            max_pages = int(os.environ.get("WATCHDOG_MAX_TED_PAGES", DEFAULT_MAX_TED_PAGES))
        except ValueError:
            max_pages = DEFAULT_MAX_TED_PAGES
    max_pages = max(1, min(max_pages, 100))
    query = f"CY IN ({countries}) AND PD >= {since}"
    notices, page_token, total_available = [], None, None
    pages_fetched, last_page_size = 0, 0
    endpoint = "https://api.ted.europa.eu/v3/notices/search"
    for _ in range(max_pages):
        payload = {
            "query": query,
            "fields": ["publication-number", "publication-date", "notice-type", "notice-title",
                       "buyer-name", "buyer-country", "classification-cpv"],
            "limit": TED_PAGE_SIZE,
            "paginationMode": "ITERATION",
        }
        if page_token:
            payload["iterationNextToken"] = page_token
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "User-Agent": "SignalBefore-Maritime/2.0"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        batch = data.get("notices") or []
        if not isinstance(batch, list):
            raise RuntimeError("TED search response field 'notices' was not a list")
        notices.extend(batch)
        pages_fetched += 1
        last_page_size = len(batch)
        reported_total = _int_or_none(data.get("totalNoticeCount", data.get("total")))
        if reported_total is not None:
            total_available = reported_total
        next_token = data.get("iterationNextToken")
        if not batch or not next_token:
            page_token = None
            break
        page_token = str(next_token)

    truncated = bool(
        (total_available is not None and len(notices) < total_available)
        or (total_available is None and pages_fetched >= max_pages and last_page_size == TED_PAGE_SIZE)
    )
    return {
        "notices": notices,
        "coverage": {
            "query_start": since,
            "lookback_days": LOOKBACK_DAYS,
            "pagination_mode": "ITERATION",
            "page_size": TED_PAGE_SIZE,
            "max_pages": max_pages,
            "pages_fetched": pages_fetched,
            "notices_fetched": len(notices),
            "total_available": total_available,
            "next_cursor": page_token if truncated else None,
            "complete": not truncated,
            "truncated": truncated,
        },
    }


def write_briefing(profile: dict, run: dict, new_recs: list, seed: list, now: datetime) -> str:
    BRIEF_DIR.mkdir(parents=True, exist_ok=True)
    path = BRIEF_DIR / f"{now.strftime('%Y%m%dT%H%M%SZ')}.md"
    today = now.strftime("%Y-%m-%d")
    opening = sorted((w for w in seed if str(w.get("expected_window_start", "")) <= today <= str(w.get("expected_window_end", "9999"))),
                     key=lambda w: str(w.get("expected_window_end", "")))[:3]
    lines = [
        f"# {profile.get('label', profile.get('name'))} briefing, {run['swept_at']}",
        "",
        f"Run #{run['run_no']} ({run['trigger']}). Checked {run['ted_checked']} TED notices from the last {LOOKBACK_DAYS} days "
        f"across {run.get('ted_coverage', {}).get('pages_fetched', 0)} page(s); "
        f"{run['matched_count']} actionable notice(s) match this supplier's CPV divisions {', '.join(profile.get('cpvs') or [])}. "
        f"Coverage: {'TRUNCATED at the page cap' if run.get('ted_coverage', {}).get('truncated') else 'complete'}.",
        f"Memory: {run['total_tracked_on_disk']} notices tracked on disk; {run['new_seen']} are new since run #{run['run_no'] - 1}."
        if run["run_no"] > 1 else f"Memory: first run, {run['total_tracked_on_disk']} notices stored.",
        "",
        "## New since the previous run" if new_recs else "## Nothing new since the previous run",
    ]
    for r in new_recs[:10]:
        lines.append(f"- {r['pub_date']} · {r['buyer']} · {r['title']} ({r['notice_type']}, "
                     f"https://ted.europa.eu/en/notice/-/detail/{r['pub_number']})")
    if opening:
        lines += ["", "## Watch windows open right now (from the seeded SignalBefore watchlist)"]
        for w in opening:
            lines.append(f"- {w.get('buyer_name')} · {w.get('category_short') or w.get('predicted_category')} · "
                         f"{w.get('expected_window_start')} to {w.get('expected_window_end')} [{w.get('playbook_id')}]")
    text = "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")
    return path.name


def run_sweep(trigger: str = "manual") -> dict:
    now = datetime.now(timezone.utc)
    profile = load_json(PROFILE_PATH, {"name": "watchdog", "countries": ["FIN", "SWE"], "cpvs": ["72"]})
    seed = load_json(SEED_PATH, [])
    seen = set(load_json(SEEN_PATH, []))
    prev_runs = read_runs()
    notices = fetch_ted(profile, now)
    coverage = notices["coverage"]
    notice_rows = notices["notices"]

    target_cpvs = set(profile.get("cpvs") or [])
    matched, new_recs = [], []
    excluded_notice_types = 0
    accepted_notice_types = {}
    for n in notice_rows:
        notice_type = notice_type_code(n.get("notice-type"))
        if not is_actionable_notice_type(notice_type):
            excluded_notice_types += 1
            continue
        accepted_notice_types[notice_type] = accepted_notice_types.get(notice_type, 0) + 1
        pub = str(n.get("publication-number") or "")
        cpvs = [str(c)[:2] for c in (n.get("classification-cpv") or [])]
        if not pub or (target_cpvs and not (set(cpvs) & target_cpvs)):
            continue
        rec = {
            "pub_number": pub,
            "pub_date": str(n.get("publication-date") or "")[:10],
            "notice_type": notice_type,
            "buyer": pick(n.get("buyer-name"))[:120],
            "cpvs": sorted(set(cpvs))[:3],
            "title": pick(n.get("notice-title"))[:140],
        }
        matched.append(rec)
        if pub not in seen:
            seen.add(pub)
            new_recs.append(rec)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SEEN_PATH.write_text(json.dumps(sorted(seen), indent=2), encoding="utf-8")
    run = {
        "run_no": len(prev_runs) + 1,
        "runner_version": RUNNER_VERSION,
        "agent": profile.get("name"),
        "trigger": trigger,
        "swept_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ted_checked": len(notice_rows),
        "actionable_notice_count": sum(accepted_notice_types.values()),
        "excluded_notice_type_count": excluded_notice_types,
        "notice_type_filter": {
            "allow_prefixes": list(ACTIONABLE_NOTICE_TYPE_PREFIXES),
            "allow_exact": sorted(ACTIONABLE_NOTICE_TYPES),
            "accepted_counts": accepted_notice_types,
        },
        "ted_coverage": coverage,
        "matched_count": len(matched),
        "new_seen": len(new_recs),
        "total_tracked_on_disk": len(seen),
        "new_pub_numbers": [r["pub_number"] for r in new_recs][:50],
    }
    run["briefing"] = write_briefing(profile, run, new_recs, seed, now)
    with RUNS_PATH.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(run, ensure_ascii=False) + "\n")
    ALERTS_PATH.write_text(json.dumps(dict(run, latest_matches=matched[:5], new_matches=new_recs[:10]),
                                      indent=2, ensure_ascii=False), encoding="utf-8")
    summary = {k: run[k] for k in ("agent", "run_no", "trigger", "swept_at", "ted_checked", "actionable_notice_count",
                                   "excluded_notice_type_count", "notice_type_filter", "ted_coverage", "matched_count",
                                   "new_seen", "total_tracked_on_disk", "briefing")}
    summary["sample_latest"] = (new_recs or matched or [None])[0]
    return summary


def run_memory() -> dict:
    """Evidence of persistent state: run history, what changed between the last two runs, latest briefing."""
    runs = read_runs()
    briefings = sorted(p.name for p in BRIEF_DIR.glob("*.md")) if BRIEF_DIR.exists() else []
    last, prev = (runs[-1] if runs else None), (runs[-2] if len(runs) > 1 else None)
    diff = None
    if last and prev:
        diff = {
            "from_run": prev["run_no"], "to_run": last["run_no"],
            "from_at": prev["swept_at"], "to_at": last["swept_at"],
            "tracked_before": prev["total_tracked_on_disk"], "tracked_after": last["total_tracked_on_disk"],
            "new_notices": last.get("new_pub_numbers", []),
        }
    latest_text = (BRIEF_DIR / briefings[-1]).read_text(encoding="utf-8") if briefings else ""
    return {
        "agent": (load_json(PROFILE_PATH, {}) or {}).get("name"),
        "runner_version": RUNNER_VERSION,
        "runs_total": len(runs),
        "first_run_at": runs[0]["swept_at"] if runs else None,
        "triggers": sorted({r.get("trigger", "?") for r in runs}),
        "tracked_on_disk": len(load_json(SEEN_PATH, [])),
        "runs": [{k: r.get(k) for k in ("run_no", "trigger", "swept_at", "ted_checked", "actionable_notice_count",
                                         "excluded_notice_type_count", "ted_coverage", "matched_count", "new_seen",
                                         "total_tracked_on_disk", "briefing")} for r in runs[-12:]],
        "diff_last_two_runs": diff,
        "briefings_on_disk": len(briefings),
        "latest_briefing_name": briefings[-1] if briefings else None,
        "latest_briefing": latest_text[:4000],
    }



def call_openrouter(model: str, messages: list, timeout: int) -> str:
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        return ""
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps({"model": model, "messages": messages, "max_tokens": 350, "temperature": 0.2}).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        d = json.loads(resp.read().decode("utf-8"))
        return str((d.get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()


def run_ask(question: str) -> dict:
    profile = load_json(PROFILE_PATH, {"name": "watchdog", "label": "Supplier Watchdog"})
    seed = load_json(SEED_PATH, [])
    mem = run_memory()
    memory_ctx = {k: mem[k] for k in ("runs_total", "first_run_at", "tracked_on_disk", "diff_last_two_runs", "latest_briefing")}
    context_txt = json.dumps({"profile": profile, "watchlist_2027": seed[:8], "memory": memory_ctx}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": (
            f"You are SignalBefore's 24/7 Watchdog Agent ({profile.get('label')}) running inside Maritime. "
            "Answer concisely using ONLY the buyers, dates, rule IDs and run history in the JSON context.")},
        {"role": "user", "content": f"Question: {question}\n\nGrounded /data context:\n{context_txt}"},
    ]
    for model, tout in [("google/gemma-4-31b-it:free", 6), ("google/gemini-2.5-flash", 20)]:
        try:
            reply = call_openrouter(model, messages, tout)
            if reply:
                return {"model_used": model, "reply": reply}
        except Exception:
            continue
    return {"model_used": "deterministic-fallback",
            "reply": f"{mem['runs_total']} sweeps on disk since {mem['first_run_at']}; {mem['tracked_on_disk']} TED "
                     f"notices tracked; {len(seed)} seeded 2027 leads for {profile.get('label')}."}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--sweep", action="store_true")
    p.add_argument("--trigger", type=str, default="manual")
    p.add_argument("--memory", action="store_true")
    p.add_argument("--ask", type=str, default="")
    args = p.parse_args()
    if args.sweep:
        print(json.dumps(run_sweep(args.trigger), ensure_ascii=False))
    elif args.memory:
        print(json.dumps(run_memory(), ensure_ascii=False))
    elif args.ask:
        print(json.dumps(run_ask(args.ask), ensure_ascii=False))


if __name__ == "__main__":
    main()

