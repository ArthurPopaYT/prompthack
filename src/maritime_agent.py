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
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = ROOT_DIR / ".env"
OUT_DIR = ROOT_DIR / "outputs"
SCHEDULE_CONFIGURED = "0 */6 * * *"
DELIVERY_STATUS = "cron_prompt_not_delivered_to_zeroclaw"
NORDIC_OPEN_LIST_COUNTRIES = {"FIN", "SWE", "DNK", "NOR"}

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
    """Resolve only one exact name; never substitute another account agent."""
    matches = [a for a in (client.agents.list(name=agent_name) or []) if a.get("name") == agent_name]
    if len(matches) != 1:
        return None
    return matches[0].get("id")


def _saved_status(offline: bool = False) -> Dict[str, Any]:
    try:
        configured_agents = json.loads((OUT_DIR / "maritime_agents.json").read_text(encoding="utf-8"))
        if not isinstance(configured_agents, list):
            configured_agents = []
    except (OSError, json.JSONDecodeError):
        configured_agents = []
    memory = load_memory_snapshot() or {}
    memory_by_name = {a.get("agent"): a for a in memory.get("agents", []) if isinstance(a, dict)}
    config_by_name = {a.get("name"): a for a in configured_agents if isinstance(a, dict)}
    agents_out = []
    for persona in SUPPLIER_PERSONAS:
        saved = config_by_name.get(persona["name"], {})
        mem = memory_by_name.get(persona["name"], {})
        runs = mem.get("runs") or []
        last_run = runs[-1].get("swept_at") if runs else None
        agents_out.append({
            "id": saved.get("agent_id") or mem.get("agent_id"),
            "name": persona["name"],
            "label": persona["label"],
            "state": "saved snapshot" if saved else "not present in snapshot",
            "schedule_configured": saved.get("cron") or SCHEDULE_CONFIGURED,
            "last_successful_run": last_run,
            "delivery_status": DELIVERY_STATUS,
        })
    last_success = max((a["last_successful_run"] for a in agents_out if a["last_successful_run"]), default=None)
    return {
        "configured": bool(configured_agents),
        "sdk_installed": True,
        "mode": "offline_snapshot" if offline else ("saved_snapshot" if configured_agents else "local_preview"),
        "schedule_configured": SCHEDULE_CONFIGURED if configured_agents else None,
        "last_successful_run": last_success,
        "last_successful_run_source": memory.get("generated_at") or "not recorded",
        "delivery_status": DELIVERY_STATUS if configured_agents else "not_configured",
        "snapshot_as_of": memory.get("generated_at"),
        "agents": agents_out,
    }


def get_watchdog_status(offline: bool = False) -> Dict[str, Any]:
    if offline:
        return _saved_status(offline=True)
    key = load_maritime_key()
    if not key:
        saved = _saved_status()
        saved["configured"] = False
        saved["mode"] = "saved_snapshot" if saved["agents"] else "local_preview"
        return saved
    try:
        from maritime import Maritime
        client = Maritime(api_key=key, timeout=15.0)
        live_list = client.agents.list()
        by_name = {a.get("name"): a for a in live_list}
        saved = _saved_status()
        saved_by_name = {a.get("name"): a for a in saved["agents"]}
        agents_out = []
        for p in SUPPLIER_PERSONAS:
            ag = by_name.get(p["name"])
            saved_agent = saved_by_name.get(p["name"], {})
            agents_out.append({
                "id": ag.get("id") if ag else None,
                "name": p["name"],
                "label": p["label"],
                "state": (ag.get("status") or "sleeping") if ag else "missing",
                "schedule_configured": saved_agent.get("schedule_configured") or SCHEDULE_CONFIGURED,
                "last_successful_run": saved_agent.get("last_successful_run"),
                "delivery_status": DELIVERY_STATUS,
            })
        found_count = sum(1 for ag in agents_out if ag["id"])
        return {
            "configured": True,
            "sdk_installed": True,
            "mode": "maritime_cloud" if found_count == len(SUPPLIER_PERSONAS) else "partial",
            "schedule_configured": SCHEDULE_CONFIGURED,
            "last_successful_run": saved.get("last_successful_run"),
            "last_successful_run_source": saved.get("last_successful_run_source"),
            "delivery_status": DELIVERY_STATUS,
            "agents": agents_out,
        }
    except Exception as exc:
        saved = _saved_status()
        saved["configured"] = True
        saved["mode"] = "saved_snapshot" if saved["agents"] else "local_preview"
        saved["error"] = str(exc)
        return saved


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
        ex = client.agents.exec(aid, "python3 /data/agent_runner.py --sweep --trigger manual", timeout=40)
        raw = str(ex.get("stdout") or "").strip()
        parsed = json.loads(raw) if raw.startswith("{") else {"raw": raw}
        sample = parsed.get("sample_latest")
        sample_txt = f"{sample.get('buyer')} ({sample.get('pub_number')}, {sample.get('pub_date')})" if isinstance(sample, dict) else str(sample)
        summary = (
            f"Maritime VM [{agent_name}] live sweep complete ({parsed.get('swept_at', '')}):\n"
            f"• Checked {parsed.get('ted_checked', 0)} recent EU TED notices -> {parsed.get('matched_count', 0)} matched persona CPVs\n"
            f"• Newly persisted to /data/seen_signals.json: {parsed.get('new_seen', 0)} (total tracked on disk: {parsed.get('total_tracked_on_disk', 0)})\n"
            + (f"• Run #{parsed['run_no']} appended to /data/runs.jsonl; briefing /data/briefings/{parsed.get('briefing')}\n"
               if parsed.get("run_no") else "")
            + f"• Latest matched notice: {sample_txt}"
        )
        return {"ok": True, "mode": "maritime_cloud", "agent_name": agent_name, "sweep": parsed, "reply": summary}
    except Exception as exc:
        return {"ok": False, "mode": "local_preview", "reply": f"Maritime VM sweep error: {exc}"}


def deploy_watchdog(focus_country: str = "ALL", focus_rule: str = "ALL") -> Dict[str, Any]:
    return sweep_watchdog("watchdog-nordic-cloud")


RUNNER_SRC = ROOT_DIR / "vm" / "agent_runner.py"
MEMORY_SNAPSHOT_PATH = OUT_DIR / "maritime_memory.json"
CRON_PROMPT = ("Run exactly this shell command and reply with its JSON output only: "
               "python3 /data/agent_runner.py --sweep --trigger cron")


def _client(timeout: float = 60.0) -> Any:
    key = load_maritime_key()
    if not key:
        raise RuntimeError("MARITIME_API_KEY not configured")
    from maritime import Maritime
    return Maritime(api_key=key, timeout=timeout)


def _exec_json(client: Any, aid: str, cmd: str, timeout: int = 50) -> Dict[str, Any]:
    ex = client.agents.exec(aid, cmd, timeout=timeout)
    raw = str(ex.get("stdout") or "").strip()
    # The runner prints exactly one JSON object; take the last line that looks like one.
    line = next((ln for ln in reversed(raw.splitlines()) if ln.strip().startswith("{")), "")
    if not line:
        raise RuntimeError(f"unexpected output (exit {ex.get('exitCode')}): {raw[:200]} {str(ex.get('stderr') or '')[:200]}")
    return json.loads(line)


def upgrade_runner(agent_names: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    """Install vm/agent_runner.py (v3, paginated TED coverage + persistent run log) on each agent's /data disk.

    Existing /data files (profile, seeded watchlist, seen_signals.json) are left untouched, so memory carries over.
    """
    import base64

    client = _client()
    names = agent_names or [p["name"] for p in SUPPLIER_PERSONAS]
    b64 = base64.b64encode(RUNNER_SRC.read_bytes()).decode("ascii")
    out = []
    for name in names:
        aid = _resolve_agent_id(client, name)
        if not aid:
            out.append({"agent": name, "ok": False, "error": "not found"})
            continue
        res = client.agents.exec(aid, f"printf '%s' '{b64}' | base64 -d > /data/agent_runner.py.new && "
                                      "mv /data/agent_runner.py.new /data/agent_runner.py && python3 -m py_compile /data/agent_runner.py",
                                 timeout=40)
        ok = res.get("exitCode", 0) == 0
        out.append({"agent": name, "ok": ok, "error": "" if ok else str(res.get("stderr") or "")[:300]})
    return out


def memory_watchdog(agent_name: str) -> Dict[str, Any]:
    """Read the agent's persistent /data memory: run history, diff between the last two runs, latest briefing."""
    try:
        client = _client()
        aid = _resolve_agent_id(client, agent_name)
        if not aid:
            raise RuntimeError(f"agent {agent_name} not found")
        mem = _exec_json(client, aid, "python3 /data/agent_runner.py --memory")
        return {"ok": True, "mode": "maritime_cloud", "agent_name": agent_name, "memory": mem,
                "read_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}
    except Exception as exc:
        snap = load_memory_snapshot()
        saved = next((a for a in (snap or {}).get("agents", []) if a.get("agent") == agent_name), None)
        if saved:
            return {"ok": True, "mode": "saved_snapshot", "agent_name": agent_name, "memory": saved,
                    "read_at": snap.get("generated_at"), "error": str(exc)}
        return {"ok": False, "mode": "local_preview", "agent_name": agent_name, "error": str(exc)}


def snapshot_memory() -> Dict[str, Any]:
    """Pull --memory from all 3 agents into outputs/maritime_memory.json (shown in the viewer, works offline)."""
    client = _client()
    agents = []
    for p in SUPPLIER_PERSONAS:
        aid = _resolve_agent_id(client, p["name"])
        try:
            mem = _exec_json(client, aid, "python3 /data/agent_runner.py --memory") if aid else {}
        except Exception as exc:
            mem = {"error": str(exc)}
        mem.setdefault("agent", p["name"])
        mem["label"] = p["label"]
        mem["agent_id"] = aid
        agents.append(mem)
    snap = {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "source": "python3 /data/agent_runner.py --memory, executed inside each Maritime agent box",
            "agents": agents}
    MEMORY_SNAPSHOT_PATH.write_text(json.dumps(snap, indent=2, ensure_ascii=False), encoding="utf-8")
    return snap


PERSONA_CPVS: Dict[str, List[str]] = {
    "watchdog-nordic-cloud": ["72", "48", "30", "32", "64"],
    "watchdog-medtech-lab": ["33", "38", "24", "85"],
    "watchdog-infra-energy": ["45", "71", "09", "31", "50", "51", "34", "60", "63", "90"],
}


def _host_agent_for(cpvs: List[str]) -> str:
    """Pick the existing agent box whose supplier persona overlaps the profile's CPV divisions most."""
    return max(PERSONA_CPVS, key=lambda n: (len(set(cpvs) & set(PERSONA_CPVS[n])), n == "watchdog-nordic-cloud"))


def deploy_profile_watchdog(profile: Dict[str, Any]) -> Dict[str, Any]:
    """Give a typed supplier profile its own persistent watchdog memory on an existing Maritime agent box.

    No new (billed) agent is created: the profile gets /data/profiles/<slug>/ on the best-matching box, and the
    v3 runner sweeps TED for it right away with WATCHDOG_DATA_DIR pointing there (cursor coverage, seen set, runs.jsonl, briefings).
    """
    import base64
    import re

    desc = str(profile.get("description") or "").strip()[:200]
    cpvs = [c for c in (profile.get("cpvs") or []) if re.fullmatch(r"\d{2}", str(c))][:12]
    countries = [c for c in (profile.get("countries") or []) if re.fullmatch(r"[A-Z]{3}", str(c))][:10]
    if profile.get("scope_confirmed") is not True:
        return {"ok": False, "mode": "local_preview", "reply": "Confirm the Nordic-only scope before deployment."}
    if not countries or not set(countries) <= NORDIC_OPEN_LIST_COUNTRIES:
        return {"ok": False, "mode": "local_preview", "reply": "Deployment is limited to the Nordic open-list corpus (FIN/SWE/DNK/NOR). Select and confirm a Nordic scope."}
    if not cpvs:
        return {"ok": False, "mode": "local_preview", "reply": "No CPV divisions matched; type what you sell first."}
    slug = (re.sub(r"[^a-z0-9]+", "-", desc.lower()).strip("-")[:40] or "profile") + "-" + "".join(cpvs)[:12]
    spec = {"name": f"profile-{slug}", "label": desc or "Custom supplier profile", "cpvs": cpvs,
            "countries": countries, "created_from": "viewer supplier matcher"}
    host = _host_agent_for(cpvs)
    try:
        client = _client(timeout=90)
        aid = _resolve_agent_id(client, host)
        if not aid:
            raise RuntimeError(f"agent {host} not found")
        b64 = base64.b64encode(json.dumps(spec, ensure_ascii=False).encode("utf-8")).decode("ascii")
        pdir = f"/data/profiles/{slug}"
        cmd = (f"mkdir -p {pdir} && printf '%s' '{b64}' | base64 -d > {pdir}/profile.json && "
               f"WATCHDOG_DATA_DIR={pdir} python3 /data/agent_runner.py --sweep --trigger deploy && "
               f"WATCHDOG_DATA_DIR={pdir} python3 /data/agent_runner.py --memory")
        ex = client.agents.exec(aid, cmd, timeout=80)
        lines = [ln for ln in str(ex.get("stdout") or "").splitlines() if ln.strip().startswith("{")]
        if len(lines) < 2:
            raise RuntimeError(f"sweep failed (exit {ex.get('exitCode')}): {str(ex.get('stderr') or '')[:200]}")
        sweep, mem = json.loads(lines[-2]), json.loads(lines[-1])
        return {"ok": True, "mode": "maritime_cloud", "agent_name": host, "profile_dir": pdir, "profile": spec,
                "sweep": sweep, "memory": mem,
                "reply": (f"Profile stored on Maritime agent box {host} at {pdir}. First sweep: {sweep['ted_checked']} TED "
                          f"notices checked, {sweep['matched_count']} match, {sweep['total_tracked_on_disk']} remembered. "
                          "Re-sweeps run on demand until Maritime delivers cron prompts to ZeroClaw.")}
    except Exception as exc:
        return {"ok": False, "mode": "local_preview", "agent_name": host, "profile": spec,
                "reply": f"Maritime deploy unavailable ({exc}). Profile not deployed."}


def load_memory_snapshot() -> Optional[Dict[str, Any]]:
    if not MEMORY_SNAPSHOT_PATH.exists():
        return None
    try:
        return json.loads(MEMORY_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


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
            return {"ok": False, "mode": "local_preview", "error": f"Agent {agent_name} not found or ambiguous on Maritime.",
                    "reply": f"Agent {agent_name} not found or ambiguous on Maritime; no other agent was selected."}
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
