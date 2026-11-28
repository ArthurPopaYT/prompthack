"""Provision & configure all 3 SignalBefore supplier watchdog agents on Maritime (maritime.sh)."""
from __future__ import annotations

import argparse
import base64
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List

from maritime import Maritime

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "outputs"
ENV_PATH = ROOT / ".env"

SUPPLIER_AGENTS: List[Dict[str, Any]] = [
    {
        "name": "watchdog-nordic-cloud",
        "external_id": "supplier-nordic-cloud",
        "label": "Nordic Cloud & AI",
        "cpvs": ["72", "48"],
        "countries": ["FIN", "SWE", "NOR", "DNK"],
        "rules": ["PB-04", "PB-06", "PB-05", "PB-07"],
        "description": "SignalBefore 24/7 Pre-Tender Watchdog for Nordic Cloud & AI suppliers (CPV 72/48).",
    },
    {
        "name": "watchdog-medtech-lab",
        "external_id": "supplier-medtech-lab",
        "label": "MedTech & Lab",
        "cpvs": ["33", "38"],
        "countries": ["FIN", "SWE", "DNK", "NOR"],
        "rules": ["PB-03", "PB-02", "PB-08"],
        "description": "SignalBefore 24/7 Pre-Tender Watchdog for MedTech & Lab Instruments (CPV 33/38).",
    },
    {
        "name": "watchdog-infra-energy",
        "external_id": "supplier-infra-energy",
        "label": "Infra & Energy",
        "cpvs": ["45", "71", "09", "50"],
        "countries": ["FIN", "SWE", "DNK", "NLD"],
        "rules": ["PB-01", "PB-07", "PB-05"],
        "description": "SignalBefore 24/7 Pre-Tender Watchdog for Infrastructure & Clean Energy (CPV 45/71/09/50).",
    },
]

IN_VM_RUNNER = '''"""In-VM 24/7 Pre-Tender Poller & Deal-Prep Responder (runs inside Maritime /data)."""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path("/data")
PROFILE_PATH = DATA_DIR / "profile.json"
SEED_PATH = DATA_DIR / "watchlist_seed.json"
SEEN_PATH = DATA_DIR / "seen_signals.json"
ALERTS_PATH = DATA_DIR / "latest_alerts.json"


def load_json(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def run_sweep() -> dict:
    profile = load_json(PROFILE_PATH, {"name": "watchdog", "countries": ["FIN", "SWE"], "cpvs": ["72"]})
    seen = set(load_json(SEEN_PATH, []))
    countries = " ".join(profile.get("countries") or ["FIN", "SWE"])
    query = f"CY IN ({countries}) AND PD >= 20261101"
    payload = {
        "query": query,
        "fields": [
            "publication-number",
            "publication-date",
            "notice-type",
            "notice-title",
            "buyer-name",
            "buyer-country",
            "classification-cpv",
        ],
        "limit": 25,
    }
    req = urllib.request.Request(
        "https://api.ted.europa.eu/v3/notices/search",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "SignalBefore-Maritime/1.0"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    notices = data.get("notices") or []
    target_cpvs = set(profile.get("cpvs") or [])
    matched = []
    new_pubs = []

    for n in notices:
        pub = str(n.get("publication-number") or "")
        cpvs = [str(c)[:2] for c in (n.get("classification-cpv") or [])]
        if target_cpvs and not (set(cpvs) & target_cpvs):
            continue
        title_obj = n.get("notice-title") or {}
        title = title_obj.get("eng") or next(iter(title_obj.values()), "") if isinstance(title_obj, dict) else str(title_obj)
        buyer_obj = n.get("buyer-name") or {}
        if isinstance(buyer_obj, dict):
            bval = buyer_obj.get("eng") or next(iter(buyer_obj.values()), "")
            buyer = bval[0] if isinstance(bval, list) and bval else str(bval)
        else:
            buyer = str(buyer_obj)
        rec = {
            "pub_number": pub,
            "pub_date": str(n.get("publication-date") or "")[:10],
            "notice_type": n.get("notice-type"),
            "buyer": buyer,
            "cpvs": cpvs[:3],
            "title": str(title)[:140],
        }
        matched.append(rec)
        if pub and pub not in seen:
            seen.add(pub)
            new_pubs.append(rec)

    SEEN_PATH.write_text(json.dumps(sorted(seen), indent=2), encoding="utf-8")
    alerts_doc = {
        "agent": profile.get("name"),
        "swept_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ted_checked": len(notices),
        "matched_count": len(matched),
        "new_seen": len(new_pubs),
        "total_tracked_on_disk": len(seen),
        "latest_matches": matched[:5],
    }
    ALERTS_PATH.write_text(json.dumps(alerts_doc, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "agent": profile.get("name"),
        "swept_at": alerts_doc["swept_at"],
        "ted_checked": len(notices),
        "matched_count": len(matched),
        "new_seen": len(new_pubs),
        "total_tracked_on_disk": len(seen),
        "sample_latest": (matched[0] if matched else (notices[0].get("publication-number") if notices else None)),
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
    alerts = load_json(ALERTS_PATH, {})
    context_txt = json.dumps({"profile": profile, "watchlist_2027": seed[:8], "latest_vm_sweep": alerts}, ensure_ascii=False)
    messages = [
        {
            "role": "system",
            "content": (
                f"You are SignalBefore's 24/7 Watchdog Agent ({profile.get('label')}) running inside Maritime. "
                "Answer concisely using ONLY the grounded buyers, dates, rule IDs, and EU Directive 2014/24/EU Art. 40 outreach steps in the JSON context."
            ),
        },
        {"role": "user", "content": f"Question: {question}\\n\\nGrounded VM /data context:\\n{context_txt}"},
    ]
    for model, tout in [("google/gemma-4-31b-it:free", 6), ("google/gemini-2.5-flash", 20)]:
        try:
            reply = call_openrouter(model, messages, tout)
            if reply:
                return {"model_used": model, "reply": reply}
        except Exception:
            continue
    return {"model_used": "deterministic-fallback", "reply": f"Tracked {len(seed)} 2027 leads on disk for {profile.get('label')}."}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--sweep", action="store_true")
    p.add_argument("--ask", type=str, default="")
    args = p.parse_args()
    if args.sweep:
        print(json.dumps(run_sweep(), ensure_ascii=False))
    elif args.ask:
        print(json.dumps(run_ask(args.ask), ensure_ascii=False))


if __name__ == "__main__":
    main()
'''


def read_env() -> Dict[str, str]:
    out: Dict[str, str] = {}
    for ln in ENV_PATH.read_text(encoding="utf-8").splitlines():
        s = ln.strip()
        if s and not s.startswith("#") and "=" in s:
            k, v = s.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def wait_active(client: Maritime, aid: str, timeout_s: int = 90) -> str:
    deadline = time.time() + timeout_s
    last = "unknown"
    while time.time() < deadline:
        st = client.agents.get(aid)
        last = str(st.get("status") or "unknown")
        if last == "active":
            return last
        if last in ("failed", "error"):
            raise RuntimeError(f"Agent {aid} entered {last} state")
        time.sleep(2.5)
    return last


def write_vm_file(client: Maritime, aid: str, remote_path: str, content: str) -> None:
    b64 = base64.b64encode(content.encode("utf-8")).decode("ascii")
    parent = str(Path(remote_path).parent).replace("\\", "/")
    cmd = f"mkdir -p {parent} && printf '%s' '{b64}' | base64 -d > {remote_path}"
    res = client.agents.exec(aid, cmd, timeout=20)
    if res.get("exitCode", 0) != 0:
        raise RuntimeError(f"Failed writing {remote_path}: {res}")


def main() -> None:
    env = read_env()
    client = Maritime(api_key=env["MARITIME_API_KEY"], timeout=45.0)
    cli = shutil.which("maritime") or shutil.which("maritime.cmd")
    watchlist = json.loads((OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8"))

    deployed_meta: List[Dict[str, Any]] = []

    for idx, spec in enumerate(SUPPLIER_AGENTS):
        name = spec["name"]
        print(f"\n=== [{idx + 1}/3] Provisioning {name} ({spec['label']}) ===", flush=True)
        desired_env = [
            {"key": "OPENROUTER_API_KEY", "value": env["OPENROUTER_API_KEY"], "secret": True},
            {"key": "OPENAI_API_KEY", "value": env["OPENROUTER_API_KEY"], "secret": True},
            {"key": "ZEROCLAW_providers__models__openai__default__uri", "value": "https://openrouter.ai/api/v1", "secret": False},
            {"key": "ZEROCLAW_providers__models__openai__default__model", "value": "google/gemini-2.5-flash", "secret": False},
            {"key": "ZEROCLAW_providers__models__openai__default__api_key", "value": env["OPENROUTER_API_KEY"], "secret": True},
        ]
        ag = client.agents.provision(
            external_id=spec["external_id"],
            name=name,
            template="zeroclaw",
            description=spec["description"],
            env=desired_env,
        )
        aid = ag["id"]
        st = wait_active(client, aid)
        print(f"  Agent ID: {aid} | status: {st}", flush=True)

        # Only set missing env vars so already-configured agents don't restart 5 times
        existing_keys = {e.get("key") for e in client.agents.list_env(aid)}
        changed_env = False
        if "ZEROCLAW_PROVIDER" in existing_keys:
            try:
                client.agents.delete_env(aid, "ZEROCLAW_PROVIDER")
                changed_env = True
            except Exception:
                pass
        for item in desired_env:
            if item["key"] not in existing_keys:
                client.agents.set_env(aid, item["key"], item["value"], secret=item["secret"])
                changed_env = True
        if changed_env:
            time.sleep(5.0)
            wait_active(client, aid)

        # Ensure /zeroclaw-data/.zeroclaw/config.toml uses openai.default + valid OpenRouter model ID
        fix_cfg = (
            "python3 -c 'from pathlib import Path; p=Path(\"/zeroclaw-data/.zeroclaw/config.toml\"); "
            "s=p.read_text() if p.exists() else \"\"; "
            "s=s.replace(\"openrouter.default\", \"openai.default\").replace(\"anthropic/claude-sonnet-4-20250514\", \"google/gemini-2.5-flash\"); "
            "p.write_text(s) if s else None'"
        )
        client.agents.exec(aid, fix_cfg)

        # Filter persona watchlist slice
        persona_leads = [
            w for w in watchlist
            if (w.get("playbook_id") in spec["rules"]) or (str(w.get("predicted_cpv", ""))[:2] in spec["cpvs"])
        ][:12]
        if not persona_leads:
            persona_leads = watchlist[:8]

        # Upload persistent /data workspace files
        write_vm_file(client, aid, "/data/profile.json", json.dumps(spec, indent=2, ensure_ascii=False))
        write_vm_file(client, aid, "/data/watchlist_seed.json", json.dumps(persona_leads, indent=2, ensure_ascii=False))
        # v3 runner (TED pagination, coverage, and persistent run log) lives in vm/agent_runner.py; IN_VM_RUNNER above is the v1 original.
        write_vm_file(client, aid, "/data/agent_runner.py", (ROOT / "vm" / "agent_runner.py").read_text(encoding="utf-8"))

        # Run initial live TED sweep inside the Maritime VM
        sweep_res = client.agents.exec(aid, "python3 /data/agent_runner.py --sweep --trigger provision", timeout=35)
        print(f"  Initial VM sweep: {sweep_res.get('stdout', '').strip()} {sweep_res.get('stderr', '').strip()}", flush=True)

        # Attach 6-hour cron trigger (skip if already created)
        if cli:
            tl = subprocess.run([cli, "triggers", "list", name, "--json"], capture_output=True, text=True, timeout=15)
            has_cron = "0 */6 * * *" in (tl.stdout or "")
            if not has_cron:
                tc = subprocess.run(
                    [
                        cli, "triggers", "create", name,
                        "--type", "cron",
                        "--cron", "0 */6 * * *",
                        "--prompt", "Run exactly this shell command and reply with its JSON output only: python3 /data/agent_runner.py --sweep --trigger cron",
                        "--json",
                    ],
                    capture_output=True, text=True, timeout=20,
                )
                print(f"  Cron trigger (0 */6 * * *): exit={tc.returncode} {tc.stdout.strip()[:160]}")
            else:
                print("  Cron trigger (0 */6 * * *): already attached")

        deployed_meta.append(
            {
                "name": name,
                "agent_id": aid,
                "external_id": spec["external_id"],
                "label": spec["label"],
                "cpvs": spec["cpvs"],
                "countries": spec["countries"],
                "rules": spec["rules"],
                "cron": "0 */6 * * *",
                "seeded_leads": len(persona_leads),
            }
        )

    # Test --ask on watchdog-nordic-cloud + native maritime chat
    first_id = deployed_meta[0]["agent_id"]
    ask_res = client.agents.exec(first_id, 'python3 /data/agent_runner.py --ask "Which Nordic IT leads should we prioritize first?"')
    print("\n=== In-VM --ask Verification ===")
    print(ask_res.get("stdout", "").strip()[:500])

    if cli:
        try:
            client.agents.restart(first_id)
            wait_active(client, first_id)
            mc = subprocess.run([cli, "chat", "watchdog-nordic-cloud", "Confirm your role in one short sentence.", "--json"], capture_output=True, text=True, timeout=35)
            print("\n=== Native `maritime chat` Verification ===")
            print((mc.stdout or mc.stderr).strip()[:300])
        except Exception as exc:
            print("Native chat check note:", exc)

    # Sleep non-primary agents so idle VMs don't sit awake unnecessarily
    for item in deployed_meta[1:]:
        try:
            client.agents.sleep(item["agent_id"])
            print(f"  Slept idle agent: {item['name']}")
        except Exception:
            pass

    (OUT_DIR / "maritime_agents.json").write_text(json.dumps(deployed_meta, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nSaved 3 Maritime supplier agents metadata to {OUT_DIR / 'maritime_agents.json'}")


if __name__ == "__main__":
    main()
