"""Maritime 24/7 Per-Supplier Pre-Tender Watchdog Integration (maritime.sh).

Drives 3 isolated Maritime ZeroClaw Agent Boxes (`watchdog-nordic-cloud`,
`watchdog-medtech-lab`, `watchdog-infra-energy`) with persistent `/data` workspaces
and 6-hour cron schedules (`0 */6 * * *`), using OpenRouter (`gemma-4-31b-it:free`
with instant `gemini-2.5-flash` fallback) at $0 Maritime AI credit cost.
"""
from __future__ import annotations

import json
import os
import shlex
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
OUT_DIR = ROOT_DIR / "outputs"

SUPPLIER_PERSONAS: List[Dict[str, str]] = [
    {"name": "watchdog-nordic-cloud", "label": "Nordic Cloud & AI", "external_id": "supplier-nordic-cloud"},
    {"name": "watchdog-medtech-lab", "label": "MedTech & Lab", "external_id": "supplier-medtech-lab"},
    {"name": "watchdog-infra-energy", "label": "Infra & Energy", "external_id": "supplier-infra-energy"},
]


def _read_env_file() -> Dict[str, str]:
    vals: Dict[str, str] = {}
    if ENV_PATH.exists():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith("#") and "=" in s:
                k, v = s.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def load_maritime_key() -> Optional[str]:
    return os.environ.get("MARITIME_API_KEY", "").strip() or _read_env_file().get("MARITIME_API_KEY")


def save_maritime_key(api_key: str) -> None:
    vals = _read_env_file()
    clean = api_key.strip()
    if clean:
        vals["MARITIME_API_KEY"] = clean
        os.environ["MARITIME_API_KEY"] = clean
    else:
        vals.pop("MARITIME_API_KEY", None)
        os.environ.pop("MARITIME_API_KEY", None)
    lines = [f"{k}={v}" for k, v in vals.items() if v]
    ENV_PATH.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def _resolve_agent_id(client: Any, agent_name: str) -> Optional[str]:
    agents = client.agents.list(name=agent_name)
    if agents:
        return agents[0].get("id")
    all_agents = client.agents.list()
    return all_agents[0].get("id") if all_agents else None


def get_watchdog_status() -> Dict[str, Any]:
    key = load_maritime_key()
    if not key:
        return {
            "configured": False,
            "sdk_installed": True,
            "mode": "local_preview",
            "cron": "0 */6 * * *",
            "agents": [],
        }
    try:
        from maritime import Maritime
        client = Maritime(api_key=key, timeout=15.0)
        live_list = client.agents.list()
        by_name = {a.get("name"): a for a in live_list}
        agents_out = []
        for p in SUPPLIER_PERSONAS:
            ag = by_name.get(p["name"])
            if ag:
                agents_out.append(
                    {
                        "id": ag.get("id"),
                        "name": p["name"],
                        "label": p["label"],
                        "state": ag.get("status") or "sleeping",
                        "cron": "0 */6 * * *",
                    }
                )
        return {
            "configured": True,
            "sdk_installed": True,
            "mode": "maritime_cloud" if agents_out else "local_preview",
            "cron": "0 */6 * * *",
            "agents": agents_out,
        }
    except Exception as exc:
        return {
            "configured": True,
            "sdk_installed": True,
            "mode": "local_preview",
            "error": str(exc),
            "agents": [],
        }


def sweep_watchdog(agent_name: str = "watchdog-nordic-cloud") -> Dict[str, Any]:
    """Wake the selected Maritime supplier Agent Box and run its live /data TED sweep."""
    key = load_maritime_key()
    if not key:
        return {"ok": False, "mode": "local_preview", "reply": "MARITIME_API_KEY not configured."}
    try:
        from maritime import Maritime
        client = Maritime(api_key=key, timeout=45.0)
        aid = _resolve_agent_id(client, agent_name)
        if not aid:
            return {"ok": False, "mode": "local_preview", "reply": f"Agent {agent_name} not found on Maritime."}
        ex = client.agents.exec(aid, "python3 /data/agent_runner.py --sweep", timeout=40)
        raw = str(ex.get("stdout") or "").strip()
        parsed = json.loads(raw) if raw.startswith("{") else {"raw": raw}
        sample = parsed.get("sample_latest")
        sample_txt = f"{sample.get('buyer')} ({sample.get('pub_number')}, {sample.get('pub_date')})" if isinstance(sample, dict) else str(sample)
        summary = (
            f"Maritime VM [{agent_name}] live sweep complete ({parsed.get('swept_at', '')}):\n"
            f"• Checked {parsed.get('ted_checked', 0)} recent EU TED notices -> {parsed.get('matched_count', 0)} matched persona CPVs\n"
            f"• Newly persisted to /data/seen_signals.json: {parsed.get('new_seen', 0)} (total tracked on disk: {parsed.get('total_tracked_on_disk', 0)})\n"
            f"• Latest matched notice: {sample_txt}"
        )
        return {"ok": True, "mode": "maritime_cloud", "agent_name": agent_name, "sweep": parsed, "reply": summary}
    except Exception as exc:
        return {"ok": False, "mode": "local_preview", "reply": f"Maritime VM sweep error: {exc}"}


def deploy_watchdog(focus_country: str = "ALL", focus_rule: str = "ALL") -> Dict[str, Any]:
    return sweep_watchdog("watchdog-nordic-cloud")


def _local_preview_reply(question: str) -> str:
    watch = json.loads((OUT_DIR / "watchlist_live.json").read_text(encoding="utf-8"))
    ql = question.lower()
    matched = [
        w for w in watch
        if any(tok in (w["buyer_name"] + " " + w.get("category_short", "") + " " + w["country"] + " " + w["playbook_id"]).lower()
               for tok in ql.split() if len(tok) >= 2)
    ] or watch[:3]
    lines = ["Local preview (add MARITIME_API_KEY to route through Maritime Cloud):"]
    for w in matched[:3]:
        step1 = w["supplier_playbook"]["action_steps"][1] if len(w["supplier_playbook"]["action_steps"]) > 1 else w["supplier_playbook"]["action_steps"][0]
        lines.append(f"• {w['buyer_name']} ({w['country']}) — {w.get('category_short')} [{w['playbook_id']}]: {step1}")
    return "\n".join(lines)


def chat_watchdog(message: str, agent_name: str = "watchdog-nordic-cloud") -> Dict[str, Any]:
    msg = message.strip()
    if not msg:
        return {"ok": False, "mode": "local_preview", "reply": "Enter a question for the watchdog."}
    key = load_maritime_key()
    if not key:
        return {"ok": True, "mode": "local_preview", "reply": _local_preview_reply(msg)}
    try:
        from maritime import Maritime
        client = Maritime(api_key=key, timeout=45.0)
        aid = _resolve_agent_id(client, agent_name)
        if not aid:
            return {"ok": True, "mode": "local_preview", "reply": _local_preview_reply(msg)}
        cmd = f"python3 /data/agent_runner.py --ask {shlex.quote(msg)}"
        ex = client.agents.exec(aid, cmd, timeout=40)
        raw = str(ex.get("stdout") or "").strip()
        if raw.startswith("{"):
            data = json.loads(raw)
            return {
                "ok": True,
                "mode": "maritime_cloud",
                "agent_name": agent_name,
                "model_used": data.get("model_used"),
                "reply": data.get("reply") or raw,
            }
        return {"ok": True, "mode": "maritime_cloud", "agent_name": agent_name, "reply": raw or _local_preview_reply(msg)}
    except Exception as exc:
        return {"ok": True, "mode": "local_preview", "error": str(exc), "reply": _local_preview_reply(msg)}
