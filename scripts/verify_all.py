"""Automated end-to-end verification of 8-rule outputs, temporal ordering, live URLs, clean UI copy, and server APIs."""
import json
import sys
import threading
from http.server import HTTPServer
from pathlib import Path
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from radar import DemoHandler

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"
VIEWER = ROOT / "viewer" / "index.html"

summary = json.loads((OUT / "metrics_summary.json").read_text(encoding="utf-8"))
rules = json.loads((OUT / "rules.json").read_text(encoding="utf-8"))
cases = json.loads((OUT / "backtest_cases.json").read_text(encoding="utf-8"))
watchlist = json.loads((OUT / "watchlist_live.json").read_text(encoding="utf-8"))

assert len(rules) == 8, f"Expected 8 rules, got {len(rules)}"
for r in rules:
    assert r["lift"] >= 1.3, f"Rule {r['playbook_id']} lift {r['lift']} < 1.3"
    assert r["test_n"] >= 50, f"Rule {r['playbook_id']} test_n {r['test_n']} < 50"

assert len(cases) >= 40, f"Expected >=40 backtest cases, got {len(cases)}"
assert len(watchlist) >= 20, f"Expected >=20 live watchlist leads, got {len(watchlist)}"

for c in cases:
    assert c["signal_date"] < c["tender_date"], f"Temporal violation in {c['case_id']}: {c['signal_date']} >= {c['tender_date']}"
    assert c["lead_time_days"] > 0, f"Non-positive lead time in {c['case_id']}"
    assert c["signal_url"].startswith("https://"), f"Bad signal URL in {c['case_id']}"
    assert c["tender_url"].startswith("https://ted.europa.eu/"), f"Bad TED URL in {c['case_id']}"

for w in watchlist:
    assert w["expected_window_end"] > "2026-11-28", f"Expired watchlist window in {w['watch_id']}"
    assert w["signal_url"].startswith("https://"), f"Bad watchlist URL in {w['watch_id']}"
    assert len(w["supplier_playbook"]["action_steps"]) >= 3

assert VIEWER.exists() and VIEWER.stat().st_size > 20000, "viewer/index.html missing or incomplete"

# Verify zero banned AI clichés in our UI template & rule definitions
banned = ["heuristics", "architectures", "closed-form breakdown", "algorithmic synergy", "seamless", "frictionless", "elevate", "unlock your potential"]
ui_src = (ROOT / "src" / "build_viewer.py").read_text(encoding="utf-8").lower()
rules_txt = json.dumps(rules).lower()
for word in banned:
    assert word not in ui_src, f"Banned word '{word}' found in src/build_viewer.py"
    assert word not in rules_txt, f"Banned word '{word}' found in rules.json"

# Spot-check live primary URLs
with httpx.Client(timeout=10.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"}) as client:
    sample_urls = [
        next(c["signal_url"] for c in cases if c["playbook_id"] == "PB-04"),
        next(c["signal_url"] for c in cases if c["playbook_id"] == "PB-03"),
        f"https://ted.europa.eu/en/notice/{cases[0]['tender_pub_number']}/xml",
    ]
    for u in sample_urls:
        r = client.get(u)
        assert r.status_code in (200, 202), f"URL check failed ({r.status_code}): {u}"
        print(f"  HTTP {r.status_code} verified: {u}")

# Test DemoHandler GET /, /api/scan, /api/maritime/status, and POST /api/maritime/action
srv = HTTPServer(("127.0.0.1", 18765), DemoHandler)
t = threading.Thread(target=srv.serve_forever, daemon=True)
t.start()
with httpx.Client(timeout=20.0) as client:
    r_root = client.get("http://127.0.0.1:18765/")
    assert r_root.status_code == 200 and "SignalBefore" in r_root.text
    r_scan = client.get("http://127.0.0.1:18765/api/scan?q=Turun%20kaupunki")
    assert r_scan.status_code == 200 and r_scan.json()["notices_scanned"] > 0
    r_ms = client.get("http://127.0.0.1:18765/api/maritime/status")
    assert r_ms.status_code == 200 and r_ms.json().get("mode") == "maritime_cloud" and len(r_ms.json().get("agents", [])) == 3
    r_sw = client.post("http://127.0.0.1:18765/api/maritime/action", json={"action": "sweep", "agentName": "watchdog-nordic-cloud"})
    assert r_sw.status_code == 200 and r_sw.json().get("ok") is True and r_sw.json().get("sweep", {}).get("ted_checked", 0) > 0
    r_mc = client.post("http://127.0.0.1:18765/api/maritime/action", json={"action": "chat", "message": "Finnish 2027 leads", "agentName": "watchdog-nordic-cloud"})
    assert r_mc.status_code == 200 and r_mc.json().get("ok") is True and r_mc.json().get("mode") == "maritime_cloud" and len(r_mc.json().get("reply", "")) > 20
    print(f"  Live endpoints verified: / , /api/scan ({r_scan.json()['notices_scanned']} notices), /api/maritime/status (3 cloud agents), /api/maritime/action (sweep + chat)")
srv.shutdown()

print("ALL VERIFICATION CHECKS PASSED:", json.dumps(summary["headline_metrics"]))
