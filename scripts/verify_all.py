"""Offline-by-default checks for SignalBefore.

Run ``uv run python scripts/verify_all.py`` for safe local checks. Pass ``--live``
to additionally probe public URLs, TED, and (when configured) Maritime sweep/chat.
"""
from __future__ import annotations

import argparse
import json
import sys
import threading
from datetime import date, datetime, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import radar  # noqa: E402
import validate_scorecard  # noqa: E402
from src.build_viewer import _safe_json, viewer_input_paths, viewer_is_current  # noqa: E402
from vm import agent_runner  # noqa: E402

OUT = ROOT / "outputs"
VIEWER = ROOT / "viewer" / "index.html"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_local_artifacts() -> tuple[dict, list, list, list]:
    required = [
        OUT / "metrics_summary.json", OUT / "rules.json", OUT / "backtest_cases.json",
        OUT / "watchlist_live.json", OUT / "scorecard.json", VIEWER,
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    assert not missing, f"required generated artifacts missing: {missing}"

    summary = read_json(OUT / "metrics_summary.json")
    rules = read_json(OUT / "rules.json")
    cases = read_json(OUT / "backtest_cases.json")
    watchlist = read_json(OUT / "watchlist_live.json")
    scorecard = read_json(OUT / "scorecard.json")

    assert isinstance(rules, list) and len(rules) == 8, f"Expected 8 engine rules, got {len(rules)}"
    assert len({r.get("playbook_id") for r in rules}) == len(rules), "duplicate playbook ids"
    assert len(cases) >= 40, f"Expected >=40 backtest cases, got {len(cases)}"
    assert len(watchlist) >= 20, f"Expected >=20 live watchlist leads, got {len(watchlist)}"
    for case in cases:
        date.fromisoformat(case["signal_date"])
        assert case["signal_url"].startswith("https://"), f"Bad signal URL in {case['case_id']}"
        if case.get("outcome") == "hit":
            date.fromisoformat(case["tender_date"])
            assert case["signal_date"] < case["tender_date"], f"Temporal violation in {case['case_id']}"
            assert case["lead_time_days"] > 0, f"Non-positive lead time in {case['case_id']}"
            assert case["tender_url"].startswith("https://ted.europa.eu/"), f"Bad TED URL in {case['case_id']}"
        else:
            date.fromisoformat(case["window_start_date"])
            date.fromisoformat(case["window_end_date"])
            assert not any(case.get(k) for k in ("tender_date", "tender_url", "tender_pub_number")), f"Miss has tender outcome in {case['case_id']}"
    for lead in watchlist:
        date.fromisoformat(lead["expected_window_start"])
        date.fromisoformat(lead["expected_window_end"])
        assert lead["expected_window_end"] >= lead["expected_window_start"], f"Invalid window in {lead['watch_id']}"
        assert lead["signal_url"].startswith("https://"), f"Bad watchlist URL in {lead['watch_id']}"
        assert len(lead["supplier_playbook"]["action_steps"]) >= 3

    errors = validate_scorecard.validate(scorecard, rules)
    assert not errors, "scorecard validation failed: " + "; ".join(errors)
    input_names = {p.name for p in viewer_input_paths()}
    assert input_names.isdisjoint({"live_scan_cache.json", "maritime_demo_alert.json"}), "runtime cache leaked into viewer fingerprint"
    assert viewer_is_current(VIEWER), "viewer/index.html is stale relative to its source/data hashes"
    html = VIEWER.read_text(encoding="utf-8").lower()
    assert "cdn.tailwindcss.com" not in html, "viewer has an external Tailwind CDN reference"
    assert "<style>" in html and "@tailwind" not in html, "viewer CSS is not an inlined build artifact"
    assert html.count('role="tab"') == 6, "the viewer must keep its six-tab layout"
    assert _safe_json({"untrusted": "</script><script>"}).find("</script>") == -1, "script JSON is not escaped"
    assert agent_runner.is_actionable_notice_type("cn-standard")
    assert agent_runner.is_actionable_notice_type("can-award")
    assert not agent_runner.is_actionable_notice_type("administrative-update")
    print("  local artifacts: schemas, dates, URLs, six tabs, inline CSS, and safe JSON passed")
    return summary, rules, cases, watchlist


def verify_runner_pagination() -> None:
    requests = []
    pages = [
        {"notices": [{"notice-type": "cn-standard"}] * 250, "totalNoticeCount": 260, "iterationNextToken": "cursor-2"},
        {"notices": [{"notice-type": "can-award"}] * 10, "totalNoticeCount": 260},
    ]

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self):
            return json.dumps(self.payload).encode("utf-8")

    def fake_urlopen(request, timeout):
        requests.append(request)
        assert timeout == 25
        return Response(pages[len(requests) - 1])

    with patch.object(agent_runner.urllib.request, "urlopen", side_effect=fake_urlopen):
        result = agent_runner.fetch_ted({"countries": ["SWE"]}, datetime.now(timezone.utc), max_pages=2)
    assert len(requests) == 2 and len(result["notices"]) == 260
    assert result["coverage"]["complete"] and not result["coverage"]["truncated"]
    next_request = json.loads(requests[1].data.decode("utf-8"))
    assert next_request["paginationMode"] == "ITERATION" and next_request["iterationNextToken"] == "cursor-2"

    capped_pages = [{"notices": [{"notice-type": "cn-standard"}] * 250, "totalNoticeCount": 500, "iterationNextToken": "cursor-2"}]
    with patch.object(agent_runner.urllib.request, "urlopen", side_effect=[Response(page) for page in capped_pages]):
        capped = agent_runner.fetch_ted({"countries": ["SWE"]}, datetime.now(timezone.utc), max_pages=1)
    assert capped["coverage"]["truncated"] and capped["coverage"]["next_cursor"] == "cursor-2"
    print("  runner pagination: iteration cursor, coverage totals, and capped/truncated state passed")


def verify_offline_http() -> None:
    old_offline, old_sessions = radar.OFFLINE_MODE, radar.SERVER_SESSIONS
    radar.OFFLINE_MODE = True
    radar.SERVER_SESSIONS = {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), radar.DemoHandler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    origin = base
    try:
        with httpx.Client(timeout=20.0) as client:
            root = client.get(base + "/")
            assert root.status_code == 200 and "SignalBefore" in root.text
            session = client.get(base + "/api/session").json()
            assert session.get("offline") is True and session.get("token")
            token = session["token"]
            with httpx.Client(timeout=10.0) as second_session:
                second_token = second_session.get(base + "/api/session").json()["token"]
                assert second_token != token, "session tokens must be unique per browser session"
                cross_session = second_session.post(
                    base + "/api/maritime/action", json={"action": "sweep"},
                    headers={"Origin": origin, "X-Session-Token": token},
                )
                assert cross_session.status_code == 403, "a session token must not work with another session cookie"
            status = client.get(base + "/api/maritime/status").json()
            assert status.get("mode") == "offline_snapshot"
            assert "schedule_configured" in status and "last_successful_run" in status and "delivery_status" in status

            scan = client.get(base + "/api/scan", params={"q": "Region Stockholm"})
            assert scan.status_code == 200 and scan.json().get("cache_status") != "unavailable"

            payload = {"action": "sweep", "agentName": "watchdog-nordic-cloud"}
            no_origin = client.post(base + "/api/maritime/action", json=payload,
                                    headers={"X-Session-Token": token})
            assert no_origin.status_code == 403
            bad_type = client.post(base + "/api/maritime/action", content=json.dumps(payload),
                                   headers={"Origin": origin, "Content-Type": "text/plain", "X-Session-Token": token})
            assert bad_type.status_code == 415
            bad_token = client.post(base + "/api/maritime/action", json=payload,
                                    headers={"Origin": origin, "X-Session-Token": "wrong-token"})
            assert bad_token.status_code == 403
            offline_action = client.post(base + "/api/maritime/action", json=payload,
                                         headers={"Origin": origin, "X-Session-Token": token})
            assert offline_action.status_code == 200
            action_data = offline_action.json()
            assert action_data.get("mode") == "offline_snapshot" and "disabled" in action_data.get("reply", "").lower()
        print("  local server: snapshot-only offline APIs, Origin/Host, JSON type, and session token passed")
    finally:
        server.shutdown()
        server.server_close()
        radar.OFFLINE_MODE, radar.SERVER_SESSIONS = old_offline, old_sessions


def verify_live(summary: dict, cases: list) -> None:
    sample_urls = [
        next(c["signal_url"] for c in cases if c["playbook_id"] == "PB-04"),
        next(c["signal_url"] for c in cases if c["playbook_id"] == "PB-03"),
        f"https://ted.europa.eu/en/notice/{cases[0]['tender_pub_number']}/xml",
    ]
    with httpx.Client(timeout=15.0, follow_redirects=True, headers={"User-Agent": "SignalBefore-verify/1.0"}) as client:
        for url in sample_urls:
            response = client.get(url)
            assert response.status_code in (200, 202), f"URL check failed ({response.status_code}): {url}"
            print(f"  HTTP {response.status_code} verified: {url}")

        old_offline, old_sessions = radar.OFFLINE_MODE, radar.SERVER_SESSIONS
        radar.OFFLINE_MODE = False
        radar.SERVER_SESSIONS = {}
        server = ThreadingHTTPServer(("127.0.0.1", 0), radar.DemoHandler)
        server.daemon_threads = True
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            session = client.get(base + "/api/session").json()
            headers = {"Origin": base, "X-Session-Token": session["token"]}
            scan = client.get(base + "/api/scan", params={"q": "Turun kaupunki"})
            assert scan.status_code == 200
            status = client.get(base + "/api/maritime/status").json()
            if status.get("configured"):
                for action in (
                    {"action": "sweep", "agentName": "watchdog-nordic-cloud"},
                    {"action": "chat", "message": "Finnish 2027 leads", "agentName": "watchdog-nordic-cloud"},
                ):
                    response = client.post(base + "/api/maritime/action", json=action, headers=headers)
                    assert response.status_code == 200, response.text
                    print(f"  explicit live Maritime action checked: {action['action']}")
            else:
                print("  Maritime sweep/chat skipped: no configured API key")
        finally:
            server.shutdown()
            server.server_close()
            radar.OFFLINE_MODE, radar.SERVER_SESSIONS = old_offline, old_sessions


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="opt in to public URL, TED, and Maritime integration requests")
    args = parser.parse_args()
    summary, _rules, cases, _watchlist = validate_local_artifacts()
    verify_runner_pagination()
    verify_offline_http()
    if args.live:
        verify_live(summary, cases)
    else:
        print("  live URL/TED/Maritime checks skipped (pass --live to opt in)")
    print("ALL VERIFICATION CHECKS PASSED:", json.dumps(summary["headline_metrics"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
